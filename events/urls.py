from django.urls import path

from . import views

app_name = "events"

urlpatterns = [
    path("", views.DashboardView.as_view(), name="dashboard"),
    path("evento/novo/", views.EventCreateView.as_view(), name="create"),
    path("evento/adentrar/", views.JoinByCodeView.as_view(), name="join_by_code"),
    path("evento/<str:code>/", views.EventDetailView.as_view(), name="detail"),
    path("evento/<str:code>/editar/", views.EventUpdateView.as_view(), name="update"),
    path("evento/<str:code>/cancelar/", views.EventCancelView.as_view(), name="cancel"),
    path("evento/<str:code>/convidar/", views.InviteView.as_view(), name="invite"),
    path("evento/<str:code>/presenca/", views.PresenceChangeView.as_view(), name="presence"),
    path("evento/<str:code>/sair/", views.LeaveEventView.as_view(), name="leave"),
    path("evento/<str:code>/remover/<int:user_id>/", views.RemoveGuestView.as_view(), name="remove_guest"),
    path(
        "evento/<str:code>/compras/novo/",
        views.ShoppingItemCreateView.as_view(),
        name="shopping_create",
    ),
    path(
        "evento/<str:code>/compras/<int:item_id>/editar/",
        views.ShoppingItemUpdateView.as_view(),
        name="shopping_update",
    ),
    path(
        "evento/<str:code>/compras/<int:item_id>/excluir/",
        views.ShoppingItemDeleteView.as_view(),
        name="shopping_delete",
    ),
    path(
        "evento/<str:code>/compras/<int:item_id>/atribuir/",
        views.ItemAssignView.as_view(),
        name="item_assign",
    ),
    path(
        "evento/<str:code>/compras/<int:item_id>/desatribuir/",
        views.ItemUnassignView.as_view(),
        name="item_unassign",
    ),
    path(
        "evento/<str:code>/compras/<int:item_id>/desatribuir/<int:user_id>/",
        views.ItemUnassignUserView.as_view(),
        name="item_unassign_user",
    ),
    path(
        "evento/<str:code>/compras/<int:item_id>/comprado/",
        views.ItemPurchaseToggleView.as_view(),
        name="item_purchase_toggle",
    ),
    path(
        "evento/<str:code>/compras/partial/",
        views.ShoppingPartialView.as_view(),
        name="shopping_partial",
    ),
    path(
        "evento/<str:code>/mural/",
        views.MuralPostView.as_view(),
        name="mural_post",
    ),
    path(
        "evento/<str:code>/mural/<int:msg_id>/editar/",
        views.MuralEditView.as_view(),
        name="mural_edit",
    ),
    path(
        "evento/<str:code>/mural/<int:msg_id>/excluir/",
        views.MuralDeleteView.as_view(),
        name="mural_delete",
    ),
    path(
        "evento/<str:code>/mural/partial/",
        views.MuralPartialView.as_view(),
        name="mural_partial",
    ),
]