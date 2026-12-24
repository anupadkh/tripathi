JAZZMIN_SETTINGS = {
    "site_title": "Tripathi Admin",
    "site_header": "Tripathi Foam Industry",
    "site_brand": "Tripathi Admin",
    "welcome_sign": "Tripathi Foam Industry",
    "copyright": "Tripathi Foam Industry",
    "search_model": ["invoices.Customer"],
    "hide_apps": ["operations"],
    "hide_models": ["invoices.customer", "stock.itemtype", "stock.warehousebalance", "stock.stockpolicy"],
    "order_with_respect_to": ["Workspace", "stock", "invoices"],
    "custom_links": {
        "Workspace": [
            {"name": "Job Orders", "url": "/stock/order/?kind=job", "permissions": ["stock.view_order"],
             "icon": "fas fa-clipboard-list"},
            {"name": "Customers", "url": "admin:invoices_customer_changelist",
             "permissions": ["invoices.view_customer"], "icon": "fas fa-users"},
            {"name": "Store Inventory", "url": "admin:stock_warehousebalance_changelist",
             "permissions": ["stock.view_warehousebalance"], "icon": "fas fa-warehouse"},
            {"name": "StoreItems", "url": "admin:stock_itemtype_changelist",
             "permissions": ["stock.view_itemtype"], "icon": "fas fa-box"},
        ],
    },
    "changeform_format": "single",
    "changeform_format_overrides": {"invoices.customer": "horizontal_tabs"},
}

JAZZMIN_UI_TWEAKS = {
    "actions_below_form": True,
}
