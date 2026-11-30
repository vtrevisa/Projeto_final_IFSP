from .models import Membership


def is_creator(user, event):
    return user.is_authenticated and event.creator_id == user.id


def can_view_event(user, event):
    if not user.is_authenticated:
        return False
    if is_creator(user, event):
        return True
    m = event.memberships.filter(user=user).first()
    return bool(m) and m.attendance != Membership.Attendance.DECLINED


def can_edit_event(user, event):
    return is_creator(user, event) and not event.is_read_only