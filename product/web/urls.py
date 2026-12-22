from django.urls import path

from web import deal_views, full_scope_views, listing_views, views

app_name = "web"

urlpatterns = [
    path("", views.home, name="home"),
    path("health/", views.health, name="health"),
    # S1a: Register & Email Verification (public)
    path("accounts/register/", views.register_view, name="register"),
    path("accounts/register/done/", views.register_done_view, name="register_done"),
    path(
        "accounts/verify/resend/",
        views.resend_verification_view,
        name="resend_verification",
    ),
    path("accounts/verify/<str:token>/", views.verify_email_view, name="verify_email"),
    # S1b: Login, Logout & Password Reset (public)
    path("accounts/login/", views.login_view, name="login"),
    path("accounts/logout/", views.logout_view, name="logout"),
    path(
        "accounts/password-reset/",
        views.password_reset_request_view,
        name="password_reset_request",
    ),
    path(
        "accounts/password-reset/done/",
        views.password_reset_done_view,
        name="password_reset_done",
    ),
    path(
        "accounts/password-reset/confirm/<str:token>/",
        views.password_reset_confirm_view,
        name="password_reset_confirm",
    ),
    path(
        "accounts/password-reset/complete/",
        views.password_reset_complete_view,
        name="password_reset_complete",
    ),
    # S1b: Protected authenticated & role-guarded views
    path("account/", views.account_profile_view, name="account_profile"),
    path("admin-panel/", full_scope_views.admin_panel_view, name="admin_panel"),
    path("admin-panel/action/", full_scope_views.admin_action_view, name="admin_action"),
    path("messages/", full_scope_views.inbox_view, name="inbox"),
    path("messages/<int:thread_id>/", full_scope_views.thread_detail_view, name="thread_detail"),
    path("listings/<int:listing_id>/message/", full_scope_views.message_seller_view, name="message_seller"),
    path("listings/<int:listing_id>/report/", full_scope_views.report_listing_view, name="report_listing"),
    path("listings/<int:listing_id>/relist/", full_scope_views.relist_view, name="listing_relist"),
    path("deals/<int:deal_id>/dispute/", full_scope_views.raise_dispute_view, name="deal_dispute"),
    # S2: Listings
    path("listings/<int:listing_id>/buy/", deal_views.buy_view, name="buy"),
    path("deals/", deal_views.my_deals_view, name="my_deals"),
    path("deals/<int:deal_id>/", deal_views.deal_detail_view, name="deal_detail"),
    path("deals/<int:deal_id>/confirm/", deal_views.confirm_receipt_view, name="deal_confirm"),
    path("deals/<int:deal_id>/decline/", deal_views.decline_view, name="deal_decline"),
    path("account/top-up/", deal_views.top_up_view, name="top_up"),
    path("api/wallet/", deal_views.api_wallet, name="api_wallet"),
    path("search/", listing_views.search_view, name="search"),
    path("api/listings/", listing_views.api_search, name="api_search"),
    path("listings/new/", listing_views.listing_create_view, name="listing_create"),
    path("listings/mine/", listing_views.my_listings_view, name="my_listings"),
    path("listings/<int:listing_id>/", listing_views.listing_detail_view, name="listing_detail"),
    path("listings/<int:listing_id>/edit/", listing_views.listing_edit_view, name="listing_edit"),
    path(
        "listings/<int:listing_id>/withdraw/",
        listing_views.listing_withdraw_view,
        name="listing_withdraw",
    ),
    path("listings/<int:listing_id>/sold/", listing_views.listing_mark_sold_view, name="listing_mark_sold"),
    path("listings/<int:listing_id>/renew/", listing_views.listing_renew_view, name="listing_renew"),
    path("listings/photos/<int:photo_id>/", listing_views.listing_photo_view, name="listing_photo"),
    path("api/listings/<int:listing_id>/", listing_views.api_listing_detail, name="api_listing_detail"),
]
