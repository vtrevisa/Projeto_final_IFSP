from datetime import datetime, time
from zoneinfo import ZoneInfo
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, models, transaction
from django.utils import timezone

from .codegen import generate_code


def _local_tz():
    return ZoneInfo(settings.TIME_ZONE)


class Event(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Ativo"
        CANCELLED = "CANCELLED", "Cancelado"

    code = models.CharField(max_length=7, unique=True, editable=False)
    title = models.CharField(max_length=200)
    location = models.CharField(max_length=255)
    starts_at = models.DateTimeField()
    creator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="created_events",
    )
    allow_guest_invites = models.BooleanField(default=False)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.ACTIVE
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("starts_at", "id")

    def __str__(self):
        return f"{self.title} [{self.code}]"

    def save(self, *args, **kwargs):
        if self.code:
            self.code = self.code.strip().upper()
        if not self._state.adding:
            return super().save(*args, **kwargs)
        for _ in range(5):
            if not self.code:
                self.code = generate_code()
            try:
                with transaction.atomic():
                    return super().save(*args, **kwargs)
            except IntegrityError:
                self.code = ""
        raise IntegrityError("Não foi possível gerar código único para o evento.")

    @property
    def ends_at(self):
        local = timezone.localtime(self.starts_at)
        return datetime.combine(local.date(), time(23, 59), tzinfo=_local_tz())

    @property
    def is_cancelled(self):
        return self.status == self.Status.CANCELLED

    @property
    def is_finished(self):
        return timezone.now() >= self.ends_at

    @property
    def is_read_only(self):
        return self.is_cancelled or self.is_finished


class Membership(models.Model):
    class Role(models.TextChoices):
        CREATOR = "CREATOR", "Criador"
        GUEST = "GUEST", "Convidado"

    class Attendance(models.TextChoices):
        PENDING = "PENDING", "Pendente"
        CONFIRMED = "CONFIRMED", "Confirmado"
        DECLINED = "DECLINED", "Recusado"

    event = models.ForeignKey(
        Event, on_delete=models.CASCADE, related_name="memberships"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    role = models.CharField(max_length=10, choices=Role.choices)
    attendance = models.CharField(
        max_length=10, choices=Attendance.choices, default=Attendance.PENDING
    )
    joined_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["event", "user"], name="uniq_membership_event_user"
            )
        ]

    def __str__(self):
        return f"{self.user} @ {self.event.code} ({self.attendance})"

class Notification(models.Model):
    class Type(models.TextChoices):
        INVITE = "INVITE", "Convite"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    event = models.ForeignKey(
        Event, on_delete=models.CASCADE, related_name="notifications"
    )
    type = models.CharField(max_length=10, choices=Type.choices)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.get_type_display()} → {self.user} @ {self.event.code}"

class ShoppingItem(models.Model):
    event = models.ForeignKey(
        Event, on_delete=models.CASCADE, related_name="shopping_items"
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    unit = models.CharField(max_length=30)
    is_purchased = models.BooleanField(default=False)
    purchased_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="purchased_items",
    )
    purchased_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="created_items",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("created_at", "id")

    def __str__(self):
        return f"{self.name} ({self.quantity} {self.unit}) @ {self.event.code}"

    @property
    def assigned_quantity(self):
        return sum((a.quantity for a in self.assignments.all()), Decimal("0"))


class ItemAssignment(models.Model):
    item = models.ForeignKey(
        ShoppingItem, on_delete=models.CASCADE, related_name="assignments"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="item_assignments",
    )
    quantity = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["item", "user"], name="uniq_item_user"
            )
        ]

    def __str__(self):
        return f"{self.user} → {self.item}: {self.quantity}"

class MuralMessage(models.Model):
    event = models.ForeignKey(
        Event, on_delete=models.CASCADE, related_name="mural_messages"
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mural_messages",
    )
    author_name = models.CharField(max_length=150)
    content = models.CharField(max_length=150)
    created_at = models.DateTimeField(auto_now_add=True)
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("created_at", "id")

    def __str__(self):
        return f"{self.author_name}: {self.content[:30]}"

    def save(self, *args, **kwargs):
        if not self.author_name and self.author_id:
            self.author_name = self.author.first_name
        super().save(*args, **kwargs)