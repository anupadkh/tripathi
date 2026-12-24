# RFC — Product-specific invoice item descriptions

**Status** — Implemented for the legacy editor and grouped print bill. The desktop API uses its existing density-group pricing. See [owner-specific invoice layouts](RFC.md#4-owner-specific-invoices).

## Decision

Add a structured description to each invoice line in [`invoices.models.Items`](invoices/models.py). An owner selects the default layout for a new invoice. Each line stores its product family and the details printed on that bill, so a later change to the owner or stock catalogue cannot change a reprint.

```python
meta_description = models.JSONField(default=dict, blank=True)
```

Keep `description` as the short, searchable product name or free-text note. Keep `qty`, `unit`, `rate`, `calculated_rate`, `price`, `taxable` and `tax_include` in their existing columns. The JSON describes the product. Stock allocations and financial calculations use their own validated fields.

## Version 1 examples

Every populated object has a `version`, a stable `family` identifier and a `details` object. Field names carry the units. Product names remain in `description`.

| Family | Example `description` | Example `meta_description` |
| --- | --- | --- |
| Foam | Cut foam sheet | `{"version":1,"family":"foam","details":{"grade":"HR"}}` |
| PE Foam | Packaging roll | `{"version":1,"family":"pe_foam","details":{"grade":"EPE","thickness_mm":3,"width_mm":1000,"roll_length_m":50}}` |
| Mattress | 6-inch Jacquard Foam Core | `{"version":1,"family":"mattress","details":{"length_in":72,"width_in":60,"height_in":6,"fabric_weave":"Jacquard","material_design":"Layered foam core"}}` |
| Sofa / furniture | Oslo sofa | `{"version":1,"family":"sofa","details":{"configuration":"3-seater","width_mm":2100,"depth_mm":900,"height_mm":850,"fabric":"Linen","finish":"Walnut"}}` |

For Foam, the existing [invoice editor](invoices/templates/invoice/index.html) already displays density, length, breadth, height, MM and base rate. Those columns remain authoritative. The optional grade supplements them. The [legacy save service](invoices/services.py) calculates MM from the dimensions using the existing divisor of 2592. Do not reinterpret those inputs as millimetres or apply that formula to another family.

For Tripathi Foam, a warehouse lookup fills **R** (`rate`). When MM × R is positive, the calculated **Rate** (`calculated_rate`) is MM × R. Preserve the existing fallback when the product is zero. Verify that the rate fetched in the search modal survives saving and reopening the bill.

For a PE Foam roll, `roll_length_m` describes one roll. An order of three rolls uses `qty=3` and the configured stock unit. Any conversion to metres belongs to the stock allocation rules.

## Mattress pricing

The quality name identifies the combination of height in inches, fabric weave and material design. The example name above is illustrative. Selecting a quality supplies those details and its dated rate per sq ft. Length and width determine the area of one mattress. The editor uses inches for both dimensions.

- Area per mattress in sq ft = length in inches × width in inches ÷ 144.
- Price per mattress = area × rate per sq ft.
- Line total before tax and discounts = price per mattress × quantity.

For example, a 72 × 60 inch mattress has an area of 30 sq ft. At रु 200 per sq ft, one costs रु 6,000 and two cost रु 12,000. A different height can select a different quality and rate, but the area stays 30 sq ft. Keep the area at full precision during calculation and apply the existing invoice rounding rules to the resulting prices.

## Entry and printing

1. The owner's layout selects the initial product form. A manual line can contain only a description and the usual pricing fields. When a [warehouse item code](RFC.md#warehouse-item-codes-and-rates) is chosen, copy its descriptive attributes into the line. Keep the item type's catalogue `meta_json` separate from the invoice's saved `meta_description`. Allow staff to adjust the displayed details before posting.
2. Send a named `meta_description` object with each line. Validate it in the server-side serializer used by the editor and API. Require a supported version and family, reject unknown keys and enforce positive dimensions. Require length, width and height for a coded mattress. The invoice editor has no separate fabric weave or material design inputs. Require the PE Foam thickness and width, the sofa configuration and roll length for rolls. Grade, sofa fabric and finish are optional.
3. Render details in a consistent order using a family-specific template fragment. Escape user-entered text and omit missing optional values. For example, a mattress line prints **6-inch Jacquard Foam Core · 72 × 60 in · 30 sq ft · रु 200/sq ft**. Use the same formatter for previews, grouped bills and PDFs.
4. Keep the current Foam grouping rules. For other families, retain separate lines whenever their descriptions or specifications differ. Two mattresses with the same price and different sizes must remain distinguishable.

## Compatibility and acceptance

- Add the field with an empty object for existing rows. An empty object selects the existing rendering path. Do not infer product families from historical free text.
- Preserve stored metadata when an older client omits the field. The current legacy save path replaces item rows, so it must match submitted line IDs to the same invoice before carrying metadata forward. Reject foreign or duplicate IDs. An explicit clear requires a valid replacement for any required attributes.
- Verify that every family survives a save, reopen and print cycle. Check that changing the owner's default or editing a catalogue entry leaves earlier bills intact.
- Verify unchanged Foam pricing and grouped output for historical rows. Check that invalid metadata rejects the whole submission before any invoice, stock or payment changes are committed.
