from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from .forms import (
    EventForm, InviteForm, JoinByCodeForm, MuralMessageForm, ShoppingItemForm,
)
from .models import (
    Event, ItemAssignment, Membership, MuralMessage, Notification, ShoppingItem,
)
from .perms import can_edit_event, can_view_event, is_creator


def _get_event_by_code(code):
    return get_object_or_404(Event, code=code.strip().upper())


class DashboardView(LoginRequiredMixin, ListView):
    template_name = "events/dashboard.html"
    context_object_name = "events"

    def get_queryset(self):
        return (
            Event.objects
            .filter(
                memberships__user=self.request.user,
                memberships__attendance__in=[
                    Membership.Attendance.PENDING,
                    Membership.Attendance.CONFIRMED,
                ],
            )
            .select_related("creator")
            .distinct()
        )

    def get_context_data(self, **kw):
        ctx = super().get_context_data(**kw)
        ctx["created_events"] = Event.objects.filter(creator=self.request.user)
        ctx["pending_notifications"] = (
            Notification.objects
            .filter(user=self.request.user, is_read=False)
            .select_related("event", "event__creator")
        )
        ctx["declined_events"] = (
            Event.objects
            .filter(
                memberships__user=self.request.user,
                memberships__attendance=Membership.Attendance.DECLINED,
            )
            .distinct()
        )
        return ctx


class EventCreateView(LoginRequiredMixin, CreateView):
    model = Event
    form_class = EventForm
    template_name = "events/event_form.html"

    def form_valid(self, form):
        with transaction.atomic():
            form.instance.creator = self.request.user
            response = super().form_valid(form)
            Membership.objects.create(
                event=self.object,
                user=self.request.user,
                role=Membership.Role.CREATOR,
                attendance=Membership.Attendance.CONFIRMED,
            )
        messages.success(self.request, f"Evento criado. Código: {self.object.code}")
        return response

    def get_success_url(self):
        return reverse("events:detail", kwargs={"code": self.object.code})


class EventDetailView(LoginRequiredMixin, DetailView):
    template_name = "events/event_detail.html"
    context_object_name = "event"

    def get_object(self, queryset=None):
        event = _get_event_by_code(self.kwargs["code"])
        if not can_view_event(self.request.user, event):
            raise PermissionDenied
        return event

    def get_context_data(self, **kw):
        ctx = super().get_context_data(**kw)
        ctx["is_creator"] = self.object.creator_id == self.request.user.id
        ctx["can_edit"] = can_edit_event(self.request.user, self.object)
        ctx["is_read_only"] = self.object.is_read_only

        my_m = self.object.memberships.filter(user=self.request.user).first()
        ctx["my_membership"] = my_m
        ctx["can_change_presence"] = (
            my_m is not None
            and my_m.role == Membership.Role.GUEST
            and not self.object.is_read_only
        )
        ctx["can_invite"] = (
            not self.object.is_read_only
            and (ctx["is_creator"] or self.object.allow_guest_invites)
        )
        ctx["can_leave"] = (
            my_m is not None
            and my_m.role == Membership.Role.GUEST
            and not self.object.is_read_only
        )

        memberships = self.object.memberships.select_related("user")
        ctx["confirmed"] = memberships.filter(attendance=Membership.Attendance.CONFIRMED)
        ctx["pending"] = memberships.filter(attendance=Membership.Attendance.PENDING)
        ctx["declined"] = memberships.filter(attendance=Membership.Attendance.DECLINED)

        ctx.update(_build_shopping_context(self.request.user, self.object))
        ctx.update(_build_mural_context(self.object))
        return ctx


class EventUpdateView(LoginRequiredMixin, UpdateView):
    model = Event
    form_class = EventForm
    template_name = "events/event_form.html"

    def get_object(self, queryset=None):
        event = _get_event_by_code(self.kwargs["code"])
        if not can_edit_event(self.request.user, event):
            raise PermissionDenied
        return event

    def get_success_url(self):
        return reverse("events:detail", kwargs={"code": self.object.code})

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Evento atualizado.")
        return response


class EventCancelView(LoginRequiredMixin, View):
    template_name = "events/event_cancel.html"

    def _get(self, request, code):
        event = _get_event_by_code(code)
        if not can_edit_event(request.user, event):
            raise PermissionDenied
        return event

    def get(self, request, code):
        return render(request, self.template_name, {"event": self._get(request, code)})

    def post(self, request, code):
        event = self._get(request, code)
        event.status = Event.Status.CANCELLED
        event.save(update_fields=["status"])
        messages.info(request, "Evento cancelado.")
        return redirect("events:detail", code=event.code)

class JoinByCodeView(LoginRequiredMixin, View):
    def post(self, request):
        form = JoinByCodeForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Informe um código válido (7 caracteres).")
            return redirect("events:dashboard")

        code = form.cleaned_data["code"]
        event = Event.objects.filter(code=code).first()
        if event is None:
            messages.error(request, "Evento não encontrado.")
            return redirect("events:dashboard")
        if event.is_cancelled:
            messages.warning(request, "Este evento foi cancelado.")
            return redirect("events:dashboard")

        existing = Membership.objects.filter(event=event, user=request.user).first()
        if existing is not None:
            if existing.attendance == Membership.Attendance.DECLINED:
                existing.attendance = Membership.Attendance.PENDING
                existing.responded_at = None
                existing.save(update_fields=["attendance", "responded_at"])
                messages.success(
                    request, f"Você reentrou no evento “{event.title}”. Confirme sua presença."
                )
            return redirect("events:detail", code=event.code)

        Membership.objects.create(
            event=event,
            user=request.user,
            role=Membership.Role.GUEST,
            attendance=Membership.Attendance.PENDING,
        )
        messages.success(request, f"Você entrou no evento “{event.title}”.")
        return redirect("events:detail", code=event.code)

class InviteView(LoginRequiredMixin, View):
    def post(self, request, code):
        event = _get_event_by_code(code)

        if event.is_read_only:
            raise PermissionDenied

        allowed = is_creator(request.user, event) or (
            event.allow_guest_invites and can_view_event(request.user, event)
        )
        if not allowed:
            raise PermissionDenied

        form = InviteForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Informe um email válido.")
            return redirect("events:detail", code=event.code)

        email = form.cleaned_data["email"]

        if email == request.user.email.lower():
            messages.error(request, "Você já está no evento.")
            return redirect("events:detail", code=event.code)

        target = get_user_model().objects.filter(email=email).first()
        if target is None:
            messages.error(request, "Usuário não cadastrado.")
            return redirect("events:detail", code=event.code)

        existing = Membership.objects.filter(event=event, user=target).first()
        if existing is not None:
            if existing.attendance == Membership.Attendance.DECLINED:
                existing.attendance = Membership.Attendance.PENDING
                existing.responded_at = None
                existing.save(update_fields=["attendance", "responded_at"])
                Notification.objects.filter(user=target, event=event).delete()
                Notification.objects.create(
                    user=target, event=event, type=Notification.Type.INVITE
                )
                messages.success(request, f"Convite reenviado a {target.first_name}.")
                return redirect("events:detail", code=event.code)
            messages.error(request, "Usuário já está no evento.")
            return redirect("events:detail", code=event.code)

        Membership.objects.create(
            event=event,
            user=target,
            role=Membership.Role.GUEST,
            attendance=Membership.Attendance.PENDING,
        )
        Notification.objects.create(
            user=target, event=event, type=Notification.Type.INVITE
        )
        messages.success(request, f"Convite enviado a {target.first_name}.")
        return redirect("events:detail", code=event.code)


class PresenceChangeView(LoginRequiredMixin, View):
    def post(self, request, code):
        event = _get_event_by_code(code)

        m = Membership.objects.filter(event=event, user=request.user).first()
        if m is None:
            raise PermissionDenied

        if event.is_read_only:
            Notification.objects.filter(user=request.user, event=event).delete()
            if event.is_cancelled:
                messages.warning(request, "Este evento foi cancelado.")
            else:
                messages.info(request, "Este evento já foi encerrado.")
            return redirect("events:dashboard")

        if m.role == Membership.Role.CREATOR:
            raise PermissionDenied

        new_attendance = request.POST.get("attendance")
        if new_attendance not in (
            Membership.Attendance.CONFIRMED,
            Membership.Attendance.DECLINED,
        ):
            messages.error(request, "Opção inválida.")
            return redirect("events:detail", code=event.code)

        m.attendance = new_attendance
        m.responded_at = timezone.now()
        m.save(update_fields=["attendance", "responded_at"])

        Notification.objects.filter(user=request.user, event=event).delete()

        if new_attendance == Membership.Attendance.DECLINED:
            messages.info(request, "Você recusou o convite.")
            return redirect("events:dashboard")

        messages.success(request, "Presença confirmada.")
        return redirect("events:detail", code=event.code)

class LeaveEventView(LoginRequiredMixin, View):
    def post(self, request, code):
        event = _get_event_by_code(code)

        m = Membership.objects.filter(event=event, user=request.user).first()
        if m is None:
            raise PermissionDenied

        if m.role == Membership.Role.CREATOR:
            messages.error(request, "Cancele o evento antes de sair.")
            return redirect("events:detail", code=event.code)

        if event.is_read_only:
            raise PermissionDenied

        m.delete()
        Notification.objects.filter(user=request.user, event=event).delete()
        messages.info(request, "Você saiu do evento.")
        return redirect("events:dashboard")


class RemoveGuestView(LoginRequiredMixin, View):
    def post(self, request, code, user_id):
        event = _get_event_by_code(code)

        if event.is_read_only:
            raise PermissionDenied
        if not is_creator(request.user, event):
            raise PermissionDenied
        if request.user.id == user_id:
            raise PermissionDenied

        m = Membership.objects.filter(event=event, user_id=user_id).first()
        if m is None:
            raise PermissionDenied

        target_name = m.user.first_name
        m.delete()
        Notification.objects.filter(user_id=user_id, event=event).delete()
        messages.info(request, f"{target_name} foi removido do evento.")
        return redirect("events:detail", code=event.code)

def _can_manage_shopping(user, event):
    return is_creator(user, event) and not event.is_read_only

def _build_shopping_context(user, event):
    shopping_items = list(
        event.shopping_items
        .select_related("purchased_by")
        .prefetch_related("assignments__user")
    )
    is_creator_flag = is_creator(user, event)
    for item in shopping_items:
        item.my_assignment = next(
            (a for a in item.assignments.all() if a.user_id == user.id),
            None,
        )
        item.can_purchase_now = (
            not event.is_read_only
            and (is_creator_flag or item.my_assignment is not None)
        )
    return {
        "event": event,
        "shopping_items": shopping_items,
        "can_manage_shopping": is_creator_flag and not event.is_read_only,
        "is_read_only": event.is_read_only,
    }


class ShoppingItemCreateView(LoginRequiredMixin, View):
    def post(self, request, code):
        event = _get_event_by_code(code)
        if not _can_manage_shopping(request.user, event):
            raise PermissionDenied

        form = ShoppingItemForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Dados inválidos para o item.")
            return redirect("events:detail", code=event.code)

        ShoppingItem.objects.create(
            event=event, created_by=request.user, **form.cleaned_data
        )
        messages.success(request, "Item adicionado.")
        return redirect("events:detail", code=event.code)


class ShoppingItemUpdateView(LoginRequiredMixin, View):
    def post(self, request, code, item_id):
        event = _get_event_by_code(code)
        if not _can_manage_shopping(request.user, event):
            raise PermissionDenied

        item = get_object_or_404(ShoppingItem, id=item_id, event=event)
        form = ShoppingItemForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Dados inválidos para o item.")
            return redirect("events:detail", code=event.code)

        for field, value in form.cleaned_data.items():
            setattr(item, field, value)
        item.save()
        messages.success(request, "Item atualizado.")
        return redirect("events:detail", code=event.code)


class ShoppingItemDeleteView(LoginRequiredMixin, View):
    def post(self, request, code, item_id):
        event = _get_event_by_code(code)
        if not _can_manage_shopping(request.user, event):
            raise PermissionDenied

        item = get_object_or_404(ShoppingItem, id=item_id, event=event)
        item.delete()
        messages.info(request, "Item removido.")
        return redirect("events:detail", code=event.code)


class ItemAssignView(LoginRequiredMixin, View):
    def post(self, request, code, item_id):
        event = _get_event_by_code(code)
        if not can_view_event(request.user, event) or event.is_read_only:
            raise PermissionDenied

        item = get_object_or_404(ShoppingItem, id=item_id, event=event)

        raw = (request.POST.get("quantity") or "").replace(",", ".").strip()
        try:
            qty = Decimal(raw)
        except (InvalidOperation, ValueError):
            messages.error(request, "Quantidade inválida.")
            return redirect("events:detail", code=event.code)

        if qty < 0:
            messages.error(request, "Quantidade inválida.")
            return redirect("events:detail", code=event.code)

        if qty == 0:
            ItemAssignment.objects.filter(item=item, user=request.user).delete()
            messages.info(request, "Você não está mais responsável por este item.")
            return redirect("events:detail", code=event.code)

        ItemAssignment.objects.update_or_create(
            item=item, user=request.user, defaults={"quantity": qty}
        )

        total = item.assigned_quantity
        if total > item.quantity:
            messages.warning(
                request,
                f"Atenção: a soma das atribuições ({total:g} {item.unit}) "
                f"ultrapassa o total do item ({item.quantity:g} {item.unit}).",
            )
        else:
            messages.success(request, "Atribuição salva.")
        return redirect("events:detail", code=event.code)


class ItemUnassignView(LoginRequiredMixin, View):
    def post(self, request, code, item_id):
        event = _get_event_by_code(code)
        if not can_view_event(request.user, event) or event.is_read_only:
            raise PermissionDenied

        item = get_object_or_404(ShoppingItem, id=item_id, event=event)
        ItemAssignment.objects.filter(item=item, user=request.user).delete()
        messages.info(request, "Atribuição removida.")
        return redirect("events:detail", code=event.code)


class ItemUnassignUserView(LoginRequiredMixin, View):
    def post(self, request, code, item_id, user_id):
        event = _get_event_by_code(code)
        if not can_edit_event(request.user, event):
            raise PermissionDenied

        item = get_object_or_404(ShoppingItem, id=item_id, event=event)
        ItemAssignment.objects.filter(item=item, user_id=user_id).delete()
        messages.info(request, "Atribuição removida.")
        return redirect("events:detail", code=event.code)


class ItemPurchaseToggleView(LoginRequiredMixin, View):
    def post(self, request, code, item_id):
        event = _get_event_by_code(code)
        if not can_view_event(request.user, event) or event.is_read_only:
            raise PermissionDenied

        item = get_object_or_404(ShoppingItem, id=item_id, event=event)
        is_assigned = item.assignments.filter(user=request.user).exists()
        if not (is_creator(request.user, event) or is_assigned):
            raise PermissionDenied

        if item.is_purchased:
            item.is_purchased = False
            item.purchased_by = None
            item.purchased_at = None
            messages.info(request, "Item desmarcado.")
        else:
            item.is_purchased = True
            item.purchased_by = request.user
            item.purchased_at = timezone.now()
            messages.success(request, "Item marcado como comprado.")
        item.save(update_fields=["is_purchased", "purchased_by", "purchased_at"])
        return redirect("events:detail", code=event.code)

class ShoppingPartialView(LoginRequiredMixin, View):
    def get(self, request, code):
        event = _get_event_by_code(code)
        if not can_view_event(request.user, event):
            raise PermissionDenied
        ctx = _build_shopping_context(request.user, event)
        response = render(request, "events/_shopping_list.html", ctx)
        response["Cache-Control"] = "no-store"
        return response

def _build_mural_context(event):
    return {
        "event": event,
        "mural_messages": event.mural_messages.select_related("author"),
    }


class MuralPostView(LoginRequiredMixin, View):
    def post(self, request, code):
        event = _get_event_by_code(code)
        if not can_view_event(request.user, event):
            raise PermissionDenied

        # Mural é writable mesmo em read_only (regra 5.5).
        form = MuralMessageForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Mensagem inválida (máximo 150 caracteres).")
            return redirect("events:detail", code=event.code)

        MuralMessage.objects.create(
            event=event,
            author=request.user,
            author_name=request.user.first_name,
            content=form.cleaned_data["content"],
        )
        messages.success(request, "Mensagem publicada.")
        return redirect("events:detail", code=event.code)


class MuralEditView(LoginRequiredMixin, View):
    def post(self, request, code, msg_id):
        event = _get_event_by_code(code)
        if not can_view_event(request.user, event):
            raise PermissionDenied

        msg = get_object_or_404(MuralMessage, id=msg_id, event=event)
        if msg.author_id != request.user.id:
            raise PermissionDenied

        form = MuralMessageForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Mensagem inválida.")
            return redirect("events:detail", code=event.code)

        msg.content = form.cleaned_data["content"]
        msg.edited_at = timezone.now()
        msg.save(update_fields=["content", "edited_at"])
        messages.success(request, "Mensagem atualizada.")
        return redirect("events:detail", code=event.code)


class MuralDeleteView(LoginRequiredMixin, View):
    def post(self, request, code, msg_id):
        event = _get_event_by_code(code)
        if not can_view_event(request.user, event):
            raise PermissionDenied

        msg = get_object_or_404(MuralMessage, id=msg_id, event=event)
        if msg.author_id != request.user.id:
            raise PermissionDenied

        msg.delete()
        messages.info(request, "Mensagem excluída.")
        return redirect("events:detail", code=event.code)


class MuralPartialView(LoginRequiredMixin, View):
    def get(self, request, code):
        event = _get_event_by_code(code)
        if not can_view_event(request.user, event):
            raise PermissionDenied

        ctx = _build_mural_context(event)
        response = render(request, "events/_mural.html", ctx)
        response["Cache-Control"] = "no-store"
        return response