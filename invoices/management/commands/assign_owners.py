from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from invoices.models import Invoice, Items, OpeningBalance, Owner, Payment
from operations.models import CustomerReceipt


class Command(BaseCommand):
    help = "Prompt for an owner separately for invoices, VAT invoices, payments and opening balances."

    def handle(self, *args, **options):
        categories = (
            ("regular invoices", Invoice.objects.filter(is_vat=False)),
            ("VAT invoices", Invoice.objects.filter(is_vat=True)),
            ("payments", Payment.objects.all()),
            ("opening balances", OpeningBalance.objects.all()),
        )
        self.stdout.write(f"Database: {transaction.get_connection().settings_dict['NAME']}")
        try:
            for label, records in categories:
                self.assign_category(label, records.filter(owner_id__isnull=True))
        except (EOFError, KeyboardInterrupt):
            self.stdout.write("\nStopped. Earlier assignments have been saved.")

    def assign_category(self, label, unassigned):
        ids = list(unassigned.values_list("pk", flat=True))
        if not ids:
            self.stdout.write(f"There are no {label} without an owner.")
            return

        owners = dict(Owner.objects.order_by("pk").values_list("pk", "name"))
        if not owners:
            raise CommandError("Create an Owner in admin before assigning records.")

        summary = f"{len(ids)} {label} without an owner"
        if unassigned.model is Invoice:
            lines = Items.objects.filter(invoice_id__in=ids).count()
            summary += f" ({lines} line items)"
        self.stdout.write(summary + ".")
        self.stdout.write("Available owners")
        for owner_id, name in owners.items():
            self.stdout.write(f"  {owner_id}  {name}")

        choices = {str(pk): pk for pk in owners}
        while True:
            self.stdout.write(f"Owner ID for all unassigned {label} (Enter to skip) > ", ending="")
            self.stdout.flush()
            choice = input().strip()
            if not choice:
                self.stdout.write(f"Skipped {label}.")
                return
            if choice in choices:
                break
            self.stderr.write("Enter an owner ID from the list.")

        owner_id = choices[choice]
        try:
            with transaction.atomic():
                owner = Owner.objects.select_for_update().filter(pk=owner_id).first()
                if owner is None or owner.name != owners[owner_id]:
                    raise CommandError("The selected owner changed. Run the command again.")
                records = unassigned.filter(pk__in=ids)
                if records.model is Payment:
                    receipts = CustomerReceipt.objects.filter(legacy_payment__in=records)
                    if receipts.filter(owner_id__isnull=False).exclude(owner_id=owner_id).exists():
                        raise CommandError("A linked receipt belongs to another company. Payments unchanged.")
                    receipts.filter(owner_id__isnull=True).update(owner_id=owner_id)
                updated = records.update(owner_id=owner_id)
                if updated != len(ids):
                    raise CommandError(f"The {label} changed. This batch was rolled back. Run the command again.")
        except IntegrityError as error:
            raise CommandError(f"Conflicting records. The {label} batch was rolled back.") from error

        self.stdout.write(self.style.SUCCESS(f"Assigned {updated} {label} to {owner_id} ({owner})."))
