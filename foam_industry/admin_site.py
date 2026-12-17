from material.admin.apps import AdminConfig
from material.admin.sites import MaterialAdminSite


class TripathiAdminSite(MaterialAdminSite):
    def _build_app_dict(self, request, label=None):
        app_dict = super()._build_app_dict(request, label)
        if label is None:
            return app_dict

        # Material returns a single app for a filtered lookup. Django expects
        # a mapping keyed by app label, including when no app is visible.
        if app_dict is None:
            return {}
        if app_dict.get("app_label") == label:
            return {label: app_dict}
        return app_dict


class TripathiAdminConfig(AdminConfig):
    default_site = "foam_industry.admin_site.TripathiAdminSite"
