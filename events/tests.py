from datetime import datetime
from decimal import Decimal

from django.urls import reverse
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone

from .codegen import generate_code
from .models import (
    Event, ItemAssignment, Membership, MuralMessage, Notification, ShoppingItem,
)

class CodegenTests(TestCase):
    def test_formato_lllnlnn(self):
        for _ in range(200):
            self.assertRegex(generate_code(), r"^[A-Z]{3}[0-9][A-Z][0-9]{2}$")

    def test_sempre_uppercase(self):
        for _ in range(50):
            code = generate_code()
            self.assertEqual(code, code.upper())


class EventModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )

    def _make(self, starts_at):
        return Event.objects.create(
            title="Churras",
            location="Casa do Dono",
            starts_at=starts_at,
            creator=self.user,
        )

    def test_code_gerado_no_formato(self):
        e = self._make(timezone.now() + timezone.timedelta(days=1))
        self.assertRegex(e.code, r"^[A-Z]{3}[0-9][A-Z][0-9]{2}$")

    def test_code_normalizado_uppercase(self):
        e = Event(
            code="abc1d23",
            title="X",
            location="Y",
            starts_at=timezone.now() + timezone.timedelta(days=1),
            creator=self.user,
        )
        e.save()
        self.assertEqual(e.code, "ABC1D23")

    def test_ends_at_e_23h59_do_mesmo_dia_no_fuso_sp(self):
        # 15/03/2026 20:00 em SP
        starts = datetime(2026, 3, 15, 20, 0, tzinfo=timezone.get_current_timezone())
        e = self._make(starts)
        local_end = timezone.localtime(e.ends_at)
        self.assertEqual(local_end.hour, 23)
        self.assertEqual(local_end.minute, 59)
        self.assertEqual(local_end.day, 15)
        self.assertEqual(local_end.month, 3)
        self.assertEqual(local_end.year, 2026)

    def test_is_finished_quando_agora_passa_do_ends_at(self):
        passado = timezone.now() - timezone.timedelta(days=2)
        e = self._make(passado)
        self.assertTrue(e.is_finished)
        self.assertTrue(e.is_read_only)

    def test_is_finished_falso_para_evento_futuro(self):
        futuro = timezone.now() + timezone.timedelta(days=2)
        e = self._make(futuro)
        self.assertFalse(e.is_finished)
        self.assertFalse(e.is_read_only)

    def test_is_read_only_quando_cancelado(self):
        futuro = timezone.now() + timezone.timedelta(days=2)
        e = self._make(futuro)
        e.status = Event.Status.CANCELLED
        e.save()
        self.assertTrue(e.is_cancelled)
        self.assertTrue(e.is_read_only)

    def test_dois_eventos_nao_recebem_mesmo_code(self):
        a = self._make(timezone.now() + timezone.timedelta(days=1))
        b = self._make(timezone.now() + timezone.timedelta(days=1))
        self.assertNotEqual(a.code, b.code)


class MembershipTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dono = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )
        cls.convidado = get_user_model().objects.create_user(
            email="convidado@exemplo.com", password="x", first_name="Convidado"
        )
        cls.event = Event.objects.create(
            title="Festa",
            location="Salão",
            starts_at=timezone.now() + timezone.timedelta(days=3),
            creator=cls.dono,
        )

    def test_membership_unica_por_evento_e_usuario(self):
        Membership.objects.create(
            event=self.event,
            user=self.convidado,
            role=Membership.Role.GUEST,
        )
        with self.assertRaises(IntegrityError):
            Membership.objects.create(
                event=self.event,
                user=self.convidado,
                role=Membership.Role.GUEST,
            )

    def test_default_attendance_e_pending(self):
        m = Membership.objects.create(
            event=self.event, user=self.convidado, role=Membership.Role.GUEST
        )
        self.assertEqual(m.attendance, Membership.Attendance.PENDING)


class EventViewsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dono = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )
        cls.outro = get_user_model().objects.create_user(
            email="outro@exemplo.com", password="x", first_name="Outro"
        )

    def _post_create(self, **overrides):
        payload = {
            "title": "Churras",
            "location": "Casa",
            "starts_at": (timezone.now() + timezone.timedelta(days=3)).strftime("%Y-%m-%dT%H:%M"),
            "allow_guest_invites": "",
        }
        payload.update(overrides)
        return self.client.post(reverse("events:create"), payload)

    def test_dashboard_redireciona_sem_login(self):
        r = self.client.get(reverse("events:dashboard"))
        self.assertEqual(r.status_code, 302)

    def test_dashboard_vazio_para_novo_usuario(self):
        self.client.force_login(self.outro)
        r = self.client.get(reverse("events:dashboard"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.context["events"]), 0)

    def test_criar_evento_cria_membership_do_criador(self):
        self.client.force_login(self.dono)
        r = self._post_create()
        self.assertEqual(r.status_code, 302)
        e = Event.objects.get(creator=self.dono)
        self.assertEqual(e.memberships.count(), 1)
        m = e.memberships.first()
        self.assertEqual(m.role, Membership.Role.CREATOR)
        self.assertEqual(m.attendance, Membership.Attendance.CONFIRMED)
        self.assertRegex(e.code, r"^[A-Z]{3}[0-9][A-Z][0-9]{2}$")

    def test_dashboard_lista_evento_do_criador(self):
        self.client.force_login(self.dono)
        self._post_create()
        r = self.client.get(reverse("events:dashboard"))
        self.assertEqual(len(r.context["events"]), 1)

    def test_detalhe_visivel_para_criador(self):
        self.client.force_login(self.dono)
        self._post_create()
        e = Event.objects.get(creator=self.dono)
        r = self.client.get(reverse("events:detail", args=[e.code]))
        self.assertEqual(r.status_code, 200)

    def test_detalhe_403_para_outro_usuario(self):
        self.client.force_login(self.dono)
        self._post_create()
        e = Event.objects.get(creator=self.dono)
        self.client.force_login(self.outro)
        r = self.client.get(reverse("events:detail", args=[e.code]))
        self.assertEqual(r.status_code, 403)

    def test_detalhe_404_para_codigo_inexistente(self):
        self.client.force_login(self.dono)
        r = self.client.get(reverse("events:detail", args=["ZZZ9Z99"]))
        self.assertEqual(r.status_code, 404)

    def test_detalhe_aceita_codigo_minusculo(self):
        self.client.force_login(self.dono)
        self._post_create()
        e = Event.objects.get(creator=self.dono)
        r = self.client.get(reverse("events:detail", args=[e.code.lower()]))
        self.assertEqual(r.status_code, 200)

    def test_update_403_para_nao_criador(self):
        self.client.force_login(self.dono)
        self._post_create()
        e = Event.objects.get(creator=self.dono)
        self.client.force_login(self.outro)
        r = self.client.get(reverse("events:update", args=[e.code]))
        self.assertEqual(r.status_code, 403)

    def test_update_ok_para_criador(self):
        self.client.force_login(self.dono)
        self._post_create()
        e = Event.objects.get(creator=self.dono)
        r = self.client.post(
            reverse("events:update", args=[e.code]),
            {
                "title": "Churras atualizado",
                "location": "Casa nova",
                "starts_at": e.starts_at.strftime("%Y-%m-%dT%H:%M"),
                "allow_guest_invites": "",
            },
        )
        self.assertEqual(r.status_code, 302)
        e.refresh_from_db()
        self.assertEqual(e.title, "Churras atualizado")

    def test_update_403_quando_cancelado(self):
        self.client.force_login(self.dono)
        self._post_create()
        e = Event.objects.get(creator=self.dono)
        e.status = Event.Status.CANCELLED
        e.save()
        r = self.client.get(reverse("events:update", args=[e.code]))
        self.assertEqual(r.status_code, 403)

    def test_update_403_quando_encerrado(self):
        self.client.force_login(self.dono)
        self._post_create(
            starts_at=(timezone.now() - timezone.timedelta(days=5)).strftime("%Y-%m-%dT%H:%M")
        )
        e = Event.objects.get(creator=self.dono)
        r = self.client.get(reverse("events:update", args=[e.code]))
        self.assertEqual(r.status_code, 403)

    def test_cancelar_403_para_nao_criador(self):
        self.client.force_login(self.dono)
        self._post_create()
        e = Event.objects.get(creator=self.dono)
        self.client.force_login(self.outro)
        r = self.client.post(reverse("events:cancel", args=[e.code]))
        self.assertEqual(r.status_code, 403)

    def test_cancelar_marca_status(self):
        self.client.force_login(self.dono)
        self._post_create()
        e = Event.objects.get(creator=self.dono)
        r = self.client.post(reverse("events:cancel", args=[e.code]))
        self.assertEqual(r.status_code, 302)
        e.refresh_from_db()
        self.assertEqual(e.status, Event.Status.CANCELLED)

class JoinByCodeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dono = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )
        cls.convidado = get_user_model().objects.create_user(
            email="convidado@exemplo.com", password="x", first_name="Convidado"
        )
        cls.event = Event.objects.create(
            title="Festa",
            location="Salão",
            starts_at=timezone.now() + timezone.timedelta(days=3),
            creator=cls.dono,
        )
        Membership.objects.create(
            event=cls.event,
            user=cls.dono,
            role=Membership.Role.CREATOR,
            attendance=Membership.Attendance.CONFIRMED,
        )

    def _post(self, code):
        return self.client.post(reverse("events:join_by_code"), {"code": code})

    def test_sem_login_redireciona(self):
        r = self._post(self.event.code)
        self.assertEqual(r.status_code, 302)
        self.assertIn("/conta/entrar/", r["Location"])

    def test_codigo_valido_cria_membership_pending(self):
        self.client.force_login(self.convidado)
        r = self._post(self.event.code)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(
            r["Location"], reverse("events:detail", args=[self.event.code])
        )
        m = Membership.objects.get(event=self.event, user=self.convidado)
        self.assertEqual(m.role, Membership.Role.GUEST)
        self.assertEqual(m.attendance, Membership.Attendance.PENDING)

    def test_codigo_minusculo_funciona(self):
        self.client.force_login(self.convidado)
        r = self._post(self.event.code.lower())
        self.assertEqual(r.status_code, 302)
        self.assertTrue(
            Membership.objects.filter(event=self.event, user=self.convidado).exists()
        )

    def test_codigo_inexistente_mostra_erro_e_nao_cria(self):
        self.client.force_login(self.convidado)
        r = self._post("ZZZ9Z99")
        self.assertRedirects(r, reverse("events:dashboard"))
        self.assertFalse(
            Membership.objects.filter(user=self.convidado).exists()
        )

    def test_codigo_com_tamanho_errado_mostra_erro(self):
        self.client.force_login(self.convidado)
        r = self._post("ABC")
        self.assertRedirects(r, reverse("events:dashboard"))
        self.assertFalse(Membership.objects.filter(user=self.convidado).exists())

    def test_ja_membro_nao_duplica(self):
        Membership.objects.create(
            event=self.event,
            user=self.convidado,
            role=Membership.Role.GUEST,
            attendance=Membership.Attendance.CONFIRMED,
        )
        self.client.force_login(self.convidado)
        r = self._post(self.event.code)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(
            Membership.objects.filter(event=self.event, user=self.convidado).count(),
            1,
        )

    def test_evento_cancelado_nao_cria_membership(self):
        self.event.status = Event.Status.CANCELLED
        self.event.save()
        self.client.force_login(self.convidado)
        r = self._post(self.event.code)
        self.assertRedirects(r, reverse("events:dashboard"))
        self.assertFalse(
            Membership.objects.filter(user=self.convidado).exists()
        )

    def test_apos_entrar_convidado_ve_o_evento(self):
        self.client.force_login(self.convidado)
        self._post(self.event.code)
        r = self.client.get(reverse("events:detail", args=[self.event.code]))
        self.assertEqual(r.status_code, 200)

    def test_convidado_nao_ve_link_editar(self):
        self.client.force_login(self.convidado)
        self._post(self.event.code)
        r = self.client.get(reverse("events:detail", args=[self.event.code]))
        html = r.content.decode()
        self.assertNotIn(reverse("events:update", args=[self.event.code]), html)
        self.assertNotIn(reverse("events:cancel", args=[self.event.code]), html)

class InviteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dono = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )
        cls.convidado = get_user_model().objects.create_user(
            email="conv@exemplo.com", password="x", first_name="Conv"
        )
        cls.event = Event.objects.create(
            title="Festa",
            location="Salão",
            starts_at=timezone.now() + timezone.timedelta(days=3),
            creator=cls.dono,
        )
        Membership.objects.create(
            event=cls.event, user=cls.dono,
            role=Membership.Role.CREATOR,
            attendance=Membership.Attendance.CONFIRMED,
        )

    def _post(self, email):
        return self.client.post(
            reverse("events:invite", args=[self.event.code]), {"email": email}
        )

    def test_criador_convida_cria_membership_e_notification(self):
        self.client.force_login(self.dono)
        r = self._post("conv@exemplo.com")
        self.assertRedirects(r, reverse("events:detail", args=[self.event.code]))
        self.assertTrue(
            Membership.objects.filter(
                event=self.event, user=self.convidado,
                attendance=Membership.Attendance.PENDING,
            ).exists()
        )
        self.assertTrue(
            Notification.objects.filter(
                user=self.convidado, event=self.event,
                type=Notification.Type.INVITE,
            ).exists()
        )

    def test_email_inexistente_nao_cria(self):
        self.client.force_login(self.dono)
        self._post("ninguem@exemplo.com")
        self.assertFalse(
            Membership.objects.filter(event=self.event).exclude(user=self.dono).exists()
        )

    def test_convidar_a_si_mesmo_nao_duplica(self):
        self.client.force_login(self.dono)
        self._post("dono@exemplo.com")
        self.assertEqual(
            Membership.objects.filter(event=self.event, user=self.dono).count(), 1
        )

    def test_convidar_membro_existente_nao_cria_notification(self):
        Membership.objects.create(
            event=self.event, user=self.convidado,
            role=Membership.Role.GUEST,
            attendance=Membership.Attendance.CONFIRMED,
        )
        self.client.force_login(self.dono)
        self._post("conv@exemplo.com")
        self.assertFalse(Notification.objects.filter(user=self.convidado).exists())

    def test_convidar_declined_reativa(self):
        m = Membership.objects.create(
            event=self.event, user=self.convidado,
            role=Membership.Role.GUEST,
            attendance=Membership.Attendance.DECLINED,
        )
        self.client.force_login(self.dono)
        self._post("conv@exemplo.com")
        m.refresh_from_db()
        self.assertEqual(m.attendance, Membership.Attendance.PENDING)
        self.assertTrue(Notification.objects.filter(user=self.convidado).exists())

    def test_convidado_sem_allow_guest_403(self):
        Membership.objects.create(
            event=self.event, user=self.convidado,
            role=Membership.Role.GUEST,
            attendance=Membership.Attendance.CONFIRMED,
        )
        self.client.force_login(self.convidado)
        r = self._post("outro@exemplo.com")
        self.assertEqual(r.status_code, 403)

    def test_convidado_com_allow_guest_funciona(self):
        self.event.allow_guest_invites = True
        self.event.save()
        Membership.objects.create(
            event=self.event, user=self.convidado,
            role=Membership.Role.GUEST,
            attendance=Membership.Attendance.CONFIRMED,
        )
        get_user_model().objects.create_user(
            email="outro@exemplo.com", password="x", first_name="Outro"
        )
        self.client.force_login(self.convidado)
        r = self._post("outro@exemplo.com")
        self.assertRedirects(r, reverse("events:detail", args=[self.event.code]))
        self.assertTrue(
            Membership.objects.filter(event=self.event, user__email="outro@exemplo.com").exists()
        )

    def test_evento_cancelado_403(self):
        self.event.status = Event.Status.CANCELLED
        self.event.save()
        self.client.force_login(self.dono)
        r = self._post("conv@exemplo.com")
        self.assertEqual(r.status_code, 403)


class PresenceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dono = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )
        cls.convidado = get_user_model().objects.create_user(
            email="conv@exemplo.com", password="x", first_name="Conv"
        )
        cls.event = Event.objects.create(
            title="Festa",
            location="Salão",
            starts_at=timezone.now() + timezone.timedelta(days=3),
            creator=cls.dono,
        )
        Membership.objects.create(
            event=cls.event, user=cls.dono,
            role=Membership.Role.CREATOR,
            attendance=Membership.Attendance.CONFIRMED,
        )
        cls.m = Membership.objects.create(
            event=cls.event, user=cls.convidado,
            role=Membership.Role.GUEST,
            attendance=Membership.Attendance.PENDING,
        )
        Notification.objects.create(
            user=cls.convidado, event=cls.event, type=Notification.Type.INVITE
        )

    def _post(self, attendance, user=None):
        user = user or self.convidado
        self.client.force_login(user)
        return self.client.post(
            reverse("events:presence", args=[self.event.code]),
            {"attendance": attendance},
        )

    def test_convidado_confirma(self):
        r = self._post("CONFIRMED")
        self.m.refresh_from_db()
        self.assertEqual(self.m.attendance, Membership.Attendance.CONFIRMED)
        self.assertRedirects(r, reverse("events:detail", args=[self.event.code]))
        self.assertFalse(
            Notification.objects.filter(user=self.convidado, event=self.event).exists()
        )

    def test_convidado_recusa(self):
        r = self._post("DECLINED")
        self.m.refresh_from_db()
        self.assertEqual(self.m.attendance, Membership.Attendance.DECLINED)
        self.assertRedirects(r, reverse("events:dashboard"))
        self.assertFalse(
            Notification.objects.filter(user=self.convidado, event=self.event).exists()
        )

    def test_criador_nao_pode_mudar_presenca(self):
        r = self._post("DECLINED", user=self.dono)
        self.assertEqual(r.status_code, 403)

    def test_read_only_bloqueia_e_redireciona(self):
        self.event.status = Event.Status.CANCELLED
        self.event.save()
        r = self._post("CONFIRMED")
        self.assertRedirects(r, reverse("events:dashboard"))

    def test_nao_membro_403(self):
        outro = get_user_model().objects.create_user(
            email="outro@exemplo.com", password="x", first_name="Outro"
        )
        r = self._post("CONFIRMED", user=outro)
        self.assertEqual(r.status_code, 403)

    def test_atendimento_invalido_nao_altera(self):
        r = self._post("TALVEZ")
        self.m.refresh_from_db()
        self.assertEqual(self.m.attendance, Membership.Attendance.PENDING)


class NotificationDashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dono = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )
        cls.convidado = get_user_model().objects.create_user(
            email="conv@exemplo.com", password="x", first_name="Conv"
        )
        cls.event = Event.objects.create(
            title="Festa",
            location="Salão",
            starts_at=timezone.now() + timezone.timedelta(days=3),
            creator=cls.dono,
        )
        Membership.objects.create(
            event=cls.event, user=cls.dono,
            role=Membership.Role.CREATOR,
            attendance=Membership.Attendance.CONFIRMED,
        )
        Membership.objects.create(
            event=cls.event, user=cls.convidado,
            role=Membership.Role.GUEST,
            attendance=Membership.Attendance.PENDING,
        )

    def test_dashboard_mostra_banner_de_convite(self):
        Notification.objects.create(
            user=self.convidado, event=self.event, type=Notification.Type.INVITE
        )
        self.client.force_login(self.convidado)
        r = self.client.get(reverse("events:dashboard"))
        html = r.content.decode()
        self.assertIn("Convites pendentes", html)
        self.assertIn(self.event.code, html)

    def test_apos_aceitar_banner_some(self):
        Notification.objects.create(
            user=self.convidado, event=self.event, type=Notification.Type.INVITE
        )
        self.client.force_login(self.convidado)
        self.client.post(
            reverse("events:presence", args=[self.event.code]),
            {"attendance": "CONFIRMED"},
        )
        r = self.client.get(reverse("events:dashboard"))
        self.assertNotIn("Convites pendentes", r.content.decode())

    def test_declined_aparece_na_secao_recusados(self):
        self.client.force_login(self.convidado)
        self.client.post(
            reverse("events:presence", args=[self.event.code]),
            {"attendance": "DECLINED"},
        )
        r = self.client.get(reverse("events:dashboard"))
        html = r.content.decode()
        self.assertIn("Recusados", html)
        self.assertIn(self.event.code, html)

class LeaveEventTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dono = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )
        cls.convidado = get_user_model().objects.create_user(
            email="conv@exemplo.com", password="x", first_name="Conv"
        )
        cls.event = Event.objects.create(
            title="Festa",
            location="Salão",
            starts_at=timezone.now() + timezone.timedelta(days=3),
            creator=cls.dono,
        )
        Membership.objects.create(
            event=cls.event, user=cls.dono,
            role=Membership.Role.CREATOR,
            attendance=Membership.Attendance.CONFIRMED,
        )
        Membership.objects.create(
            event=cls.event, user=cls.convidado,
            role=Membership.Role.GUEST,
            attendance=Membership.Attendance.CONFIRMED,
        )

    def test_convidado_sai(self):
        self.client.force_login(self.convidado)
        r = self.client.post(reverse("events:leave", args=[self.event.code]))
        self.assertRedirects(r, reverse("events:dashboard"))
        self.assertFalse(
            Membership.objects.filter(event=self.event, user=self.convidado).exists()
        )

    def test_criador_nao_sai(self):
        self.client.force_login(self.dono)
        r = self.client.post(reverse("events:leave", args=[self.event.code]))
        self.assertRedirects(r, reverse("events:detail", args=[self.event.code]))
        self.assertTrue(
            Membership.objects.filter(event=self.event, user=self.dono).exists()
        )

    def test_nao_membro_403(self):
        outro = get_user_model().objects.create_user(
            email="outro@exemplo.com", password="x", first_name="Outro"
        )
        self.client.force_login(outro)
        r = self.client.post(reverse("events:leave", args=[self.event.code]))
        self.assertEqual(r.status_code, 403)

    def test_read_only_403(self):
        self.event.status = Event.Status.CANCELLED
        self.event.save()
        self.client.force_login(self.convidado)
        r = self.client.post(reverse("events:leave", args=[self.event.code]))
        self.assertEqual(r.status_code, 403)

    def test_sair_apaga_notification_pendente(self):
        Notification.objects.create(
            user=self.convidado, event=self.event, type=Notification.Type.INVITE
        )
        self.client.force_login(self.convidado)
        self.client.post(reverse("events:leave", args=[self.event.code]))
        self.assertFalse(
            Notification.objects.filter(user=self.convidado, event=self.event).exists()
        )


class RemoveGuestTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dono = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )
        cls.convidado = get_user_model().objects.create_user(
            email="conv@exemplo.com", password="x", first_name="Conv"
        )
        cls.event = Event.objects.create(
            title="Festa",
            location="Salão",
            starts_at=timezone.now() + timezone.timedelta(days=3),
            creator=cls.dono,
        )
        Membership.objects.create(
            event=cls.event, user=cls.dono,
            role=Membership.Role.CREATOR,
            attendance=Membership.Attendance.CONFIRMED,
        )
        Membership.objects.create(
            event=cls.event, user=cls.convidado,
            role=Membership.Role.GUEST,
            attendance=Membership.Attendance.PENDING,
        )

    def test_criador_remove_convidado(self):
        self.client.force_login(self.dono)
        r = self.client.post(
            reverse("events:remove_guest", args=[self.event.code, self.convidado.id])
        )
        self.assertRedirects(r, reverse("events:detail", args=[self.event.code]))
        self.assertFalse(
            Membership.objects.filter(event=self.event, user=self.convidado).exists()
        )

    def test_remove_apaga_notification(self):
        Notification.objects.create(
            user=self.convidado, event=self.event, type=Notification.Type.INVITE
        )
        self.client.force_login(self.dono)
        self.client.post(
            reverse("events:remove_guest", args=[self.event.code, self.convidado.id])
        )
        self.assertFalse(
            Notification.objects.filter(user=self.convidado, event=self.event).exists()
        )

    def test_nao_criador_403(self):
        self.client.force_login(self.convidado)
        r = self.client.post(
            reverse("events:remove_guest", args=[self.event.code, self.convidado.id])
        )
        self.assertEqual(r.status_code, 403)

    def test_criador_nao_remove_a_si_mesmo(self):
        self.client.force_login(self.dono)
        r = self.client.post(
            reverse("events:remove_guest", args=[self.event.code, self.dono.id])
        )
        self.assertEqual(r.status_code, 403)

    def test_read_only_403(self):
        self.event.status = Event.Status.CANCELLED
        self.event.save()
        self.client.force_login(self.dono)
        r = self.client.post(
            reverse("events:remove_guest", args=[self.event.code, self.convidado.id])
        )
        self.assertEqual(r.status_code, 403)

    def test_remover_inexistente_403(self):
        self.client.force_login(self.dono)
        r = self.client.post(
            reverse("events:remove_guest", args=[self.event.code, 999999])
        )
        self.assertEqual(r.status_code, 403)


class JoinByCodeReactivationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dono = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )
        cls.convidado = get_user_model().objects.create_user(
            email="conv@exemplo.com", password="x", first_name="Conv"
        )
        cls.event = Event.objects.create(
            title="Festa",
            location="Salão",
            starts_at=timezone.now() + timezone.timedelta(days=3),
            creator=cls.dono,
        )
        Membership.objects.create(
            event=cls.event, user=cls.dono,
            role=Membership.Role.CREATOR,
            attendance=Membership.Attendance.CONFIRMED,
        )

    def test_declined_que_entra_com_codigo_vira_pending(self):
        Membership.objects.create(
            event=self.event, user=self.convidado,
            role=Membership.Role.GUEST,
            attendance=Membership.Attendance.DECLINED,
        )
        self.client.force_login(self.convidado)
        r = self.client.post(
            reverse("events:join_by_code"), {"code": self.event.code}
        )
        self.assertRedirects(r, reverse("events:detail", args=[self.event.code]))
        m = Membership.objects.get(event=self.event, user=self.convidado)
        self.assertEqual(m.attendance, Membership.Attendance.PENDING)
        self.assertIsNone(m.responded_at)

    def test_declined_que_entra_com_codigo_pode_ver_detalhe(self):
        Membership.objects.create(
            event=self.event, user=self.convidado,
            role=Membership.Role.GUEST,
            attendance=Membership.Attendance.DECLINED,
        )
        self.client.force_login(self.convidado)
        self.client.post(
            reverse("events:join_by_code"), {"code": self.event.code}
        )
        r = self.client.get(reverse("events:detail", args=[self.event.code]))
        self.assertEqual(r.status_code, 200)

class ShoppingItemCrudTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dono = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )
        cls.convidado = get_user_model().objects.create_user(
            email="conv@exemplo.com", password="x", first_name="Conv"
        )
        cls.event = Event.objects.create(
            title="Festa",
            location="Salão",
            starts_at=timezone.now() + timezone.timedelta(days=3),
            creator=cls.dono,
        )
        Membership.objects.create(
            event=cls.event, user=cls.dono,
            role=Membership.Role.CREATOR,
            attendance=Membership.Attendance.CONFIRMED,
        )
        Membership.objects.create(
            event=cls.event, user=cls.convidado,
            role=Membership.Role.GUEST,
            attendance=Membership.Attendance.CONFIRMED,
        )

    def _payload(self, **overrides):
        base = {"name": "Carne", "quantity": "10", "unit": "kg", "description": ""}
        base.update(overrides)
        return base

    def test_criador_cria_item(self):
        self.client.force_login(self.dono)
        r = self.client.post(
            reverse("events:shopping_create", args=[self.event.code]),
            self._payload(),
        )
        self.assertRedirects(r, reverse("events:detail", args=[self.event.code]))
        self.assertEqual(ShoppingItem.objects.filter(event=self.event).count(), 1)

    def test_convidado_nao_cria_item(self):
        self.client.force_login(self.convidado)
        r = self.client.post(
            reverse("events:shopping_create", args=[self.event.code]),
            self._payload(),
        )
        self.assertEqual(r.status_code, 403)

    def test_read_only_nao_cria_item(self):
        self.event.status = Event.Status.CANCELLED
        self.event.save()
        self.client.force_login(self.dono)
        r = self.client.post(
            reverse("events:shopping_create", args=[self.event.code]),
            self._payload(),
        )
        self.assertEqual(r.status_code, 403)

    def test_criador_edita_item(self):
        item = ShoppingItem.objects.create(
            event=self.event, created_by=self.dono,
            name="Carne", quantity=Decimal("10"), unit="kg",
        )
        self.client.force_login(self.dono)
        r = self.client.post(
            reverse("events:shopping_update", args=[self.event.code, item.id]),
            self._payload(name="Carne premium", quantity="12"),
        )
        self.assertRedirects(r, reverse("events:detail", args=[self.event.code]))
        item.refresh_from_db()
        self.assertEqual(item.name, "Carne premium")
        self.assertEqual(item.quantity, Decimal("12"))

    def test_convidado_nao_edita_item(self):
        item = ShoppingItem.objects.create(
            event=self.event, created_by=self.dono,
            name="Carne", quantity=Decimal("10"), unit="kg",
        )
        self.client.force_login(self.convidado)
        r = self.client.post(
            reverse("events:shopping_update", args=[self.event.code, item.id]),
            self._payload(name="hack"),
        )
        self.assertEqual(r.status_code, 403)

    def test_criador_exclui_item(self):
        item = ShoppingItem.objects.create(
            event=self.event, created_by=self.dono,
            name="Carne", quantity=Decimal("10"), unit="kg",
        )
        self.client.force_login(self.dono)
        r = self.client.post(
            reverse("events:shopping_delete", args=[self.event.code, item.id])
        )
        self.assertRedirects(r, reverse("events:detail", args=[self.event.code]))
        self.assertFalse(ShoppingItem.objects.filter(id=item.id).exists())


class ItemAssignTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dono = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )
        cls.a = get_user_model().objects.create_user(
            email="a@exemplo.com", password="x", first_name="A"
        )
        cls.b = get_user_model().objects.create_user(
            email="b@exemplo.com", password="x", first_name="B"
        )
        cls.event = Event.objects.create(
            title="Festa",
            location="Salão",
            starts_at=timezone.now() + timezone.timedelta(days=3),
            creator=cls.dono,
        )
        for u, role in [
            (cls.dono, Membership.Role.CREATOR),
            (cls.a, Membership.Role.GUEST),
            (cls.b, Membership.Role.GUEST),
        ]:
            Membership.objects.create(
                event=cls.event, user=u, role=role,
                attendance=Membership.Attendance.CONFIRMED,
            )
        cls.item = ShoppingItem.objects.create(
            event=cls.event, created_by=cls.dono,
            name="Carne", quantity=Decimal("10"), unit="kg",
        )

    def test_convidado_atribui_a_si(self):
        self.client.force_login(self.a)
        r = self.client.post(
            reverse("events:item_assign", args=[self.event.code, self.item.id]),
            {"quantity": "5"},
        )
        self.assertRedirects(r, reverse("events:detail", args=[self.event.code]))
        self.assertEqual(
            ItemAssignment.objects.get(item=self.item, user=self.a).quantity,
            Decimal("5"),
        )

    def test_atribuir_de_novo_atualiza(self):
        ItemAssignment.objects.create(item=self.item, user=self.a, quantity=Decimal("3"))
        self.client.force_login(self.a)
        self.client.post(
            reverse("events:item_assign", args=[self.event.code, self.item.id]),
            {"quantity": "7"},
        )
        self.assertEqual(
            ItemAssignment.objects.get(item=self.item, user=self.a).quantity,
            Decimal("7"),
        )

    def test_atribuir_zero_remove(self):
        ItemAssignment.objects.create(item=self.item, user=self.a, quantity=Decimal("3"))
        self.client.force_login(self.a)
        self.client.post(
            reverse("events:item_assign", args=[self.event.code, self.item.id]),
            {"quantity": "0"},
        )
        self.assertFalse(
            ItemAssignment.objects.filter(item=self.item, user=self.a).exists()
        )

    def test_atribuicao_maior_que_total_permite_com_warning(self):
        self.client.force_login(self.a)
        self.client.post(
            reverse("events:item_assign", args=[self.event.code, self.item.id]),
            {"quantity": "20"},
        )
        self.assertEqual(
            ItemAssignment.objects.get(item=self.item, user=self.a).quantity,
            Decimal("20"),
        )
        # Não bloqueia — o item existe e a soma passa de 10.
        self.assertGreater(self.item.assigned_quantity, self.item.quantity)

    def test_dois_usuarios_dividem_item(self):
        self.client.force_login(self.a)
        self.client.post(
            reverse("events:item_assign", args=[self.event.code, self.item.id]),
            {"quantity": "4"},
        )
        self.client.force_login(self.b)
        self.client.post(
            reverse("events:item_assign", args=[self.event.code, self.item.id]),
            {"quantity": "6"},
        )
        self.assertEqual(self.item.assigned_quantity, Decimal("10"))

    def test_nao_membro_403(self):
        outsider = get_user_model().objects.create_user(
            email="out@exemplo.com", password="x", first_name="Out"
        )
        self.client.force_login(outsider)
        r = self.client.post(
            reverse("events:item_assign", args=[self.event.code, self.item.id]),
            {"quantity": "5"},
        )
        self.assertEqual(r.status_code, 403)

    def test_read_only_403(self):
        self.event.status = Event.Status.CANCELLED
        self.event.save()
        self.client.force_login(self.a)
        r = self.client.post(
            reverse("events:item_assign", args=[self.event.code, self.item.id]),
            {"quantity": "5"},
        )
        self.assertEqual(r.status_code, 403)

    def test_quantidade_invalida_nao_cria(self):
        self.client.force_login(self.a)
        self.client.post(
            reverse("events:item_assign", args=[self.event.code, self.item.id]),
            {"quantity": "abc"},
        )
        self.assertFalse(
            ItemAssignment.objects.filter(item=self.item, user=self.a).exists()
        )

    def test_convidado_desatribui_a_si(self):
        ItemAssignment.objects.create(item=self.item, user=self.a, quantity=Decimal("3"))
        self.client.force_login(self.a)
        self.client.post(
            reverse("events:item_unassign", args=[self.event.code, self.item.id])
        )
        self.assertFalse(
            ItemAssignment.objects.filter(item=self.item, user=self.a).exists()
        )

    def test_criador_remove_atribuicao_de_outro(self):
        ItemAssignment.objects.create(item=self.item, user=self.a, quantity=Decimal("3"))
        self.client.force_login(self.dono)
        self.client.post(
            reverse(
                "events:item_unassign_user",
                args=[self.event.code, self.item.id, self.a.id],
            )
        )
        self.assertFalse(
            ItemAssignment.objects.filter(item=self.item, user=self.a).exists()
        )

    def test_convidado_nao_remove_atribuicao_de_outro(self):
        ItemAssignment.objects.create(item=self.item, user=self.b, quantity=Decimal("3"))
        self.client.force_login(self.a)
        r = self.client.post(
            reverse(
                "events:item_unassign_user",
                args=[self.event.code, self.item.id, self.b.id],
            )
        )
        self.assertEqual(r.status_code, 403)


class ItemPurchaseToggleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dono = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )
        cls.a = get_user_model().objects.create_user(
            email="a@exemplo.com", password="x", first_name="A"
        )
        cls.event = Event.objects.create(
            title="Festa",
            location="Salão",
            starts_at=timezone.now() + timezone.timedelta(days=3),
            creator=cls.dono,
        )
        for u, role in [
            (cls.dono, Membership.Role.CREATOR),
            (cls.a, Membership.Role.GUEST),
        ]:
            Membership.objects.create(
                event=cls.event, user=u, role=role,
                attendance=Membership.Attendance.CONFIRMED,
            )
        cls.item = ShoppingItem.objects.create(
            event=cls.event, created_by=cls.dono,
            name="Carne", quantity=Decimal("10"), unit="kg",
        )

    def test_criador_marca_comprado(self):
        self.client.force_login(self.dono)
        r = self.client.post(
            reverse("events:item_purchase_toggle", args=[self.event.code, self.item.id])
        )
        self.assertRedirects(r, reverse("events:detail", args=[self.event.code]))
        self.item.refresh_from_db()
        self.assertTrue(self.item.is_purchased)
        self.assertEqual(self.item.purchased_by, self.dono)

    def test_convidado_atribuido_marca_comprado(self):
        ItemAssignment.objects.create(item=self.item, user=self.a, quantity=Decimal("5"))
        self.client.force_login(self.a)
        self.client.post(
            reverse("events:item_purchase_toggle", args=[self.event.code, self.item.id])
        )
        self.item.refresh_from_db()
        self.assertTrue(self.item.is_purchased)

    def test_convidado_nao_atribuido_403(self):
        self.client.force_login(self.a)
        r = self.client.post(
            reverse("events:item_purchase_toggle", args=[self.event.code, self.item.id])
        )
        self.assertEqual(r.status_code, 403)

    def test_toggle_desmarca(self):
        self.item.is_purchased = True
        self.item.purchased_by = self.dono
        self.item.save()
        self.client.force_login(self.dono)
        self.client.post(
            reverse("events:item_purchase_toggle", args=[self.event.code, self.item.id])
        )
        self.item.refresh_from_db()
        self.assertFalse(self.item.is_purchased)
        self.assertIsNone(self.item.purchased_by)

    def test_read_only_403(self):
        self.event.status = Event.Status.CANCELLED
        self.event.save()
        self.client.force_login(self.dono)
        r = self.client.post(
            reverse("events:item_purchase_toggle", args=[self.event.code, self.item.id])
        )
        self.assertEqual(r.status_code, 403)

class ShoppingPartialTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dono = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )
        cls.convidado = get_user_model().objects.create_user(
            email="conv@exemplo.com", password="x", first_name="Conv"
        )
        cls.recusado = get_user_model().objects.create_user(
            email="rec@exemplo.com", password="x", first_name="Rec"
        )
        cls.event = Event.objects.create(
            title="Festa",
            location="Salão",
            starts_at=timezone.now() + timezone.timedelta(days=3),
            creator=cls.dono,
        )
        Membership.objects.create(
            event=cls.event, user=cls.dono,
            role=Membership.Role.CREATOR,
            attendance=Membership.Attendance.CONFIRMED,
        )
        Membership.objects.create(
            event=cls.event, user=cls.convidado,
            role=Membership.Role.GUEST,
            attendance=Membership.Attendance.CONFIRMED,
        )
        Membership.objects.create(
            event=cls.event, user=cls.recusado,
            role=Membership.Role.GUEST,
            attendance=Membership.Attendance.DECLINED,
        )
        ShoppingItem.objects.create(
            event=cls.event, created_by=cls.dono,
            name="Carne", quantity=Decimal("10"), unit="kg",
        )

    def _url(self):
        return reverse("events:shopping_partial", args=[self.event.code])

    def test_200_para_criador(self):
        self.client.force_login(self.dono)
        r = self.client.get(self._url())
        self.assertEqual(r.status_code, 200)
        self.assertIn('id="shopping-list"', r.content.decode())

    def test_200_para_convidado_confirmado(self):
        self.client.force_login(self.convidado)
        r = self.client.get(self._url())
        self.assertEqual(r.status_code, 200)

    def test_403_para_declined(self):
        self.client.force_login(self.recusado)
        r = self.client.get(self._url())
        self.assertEqual(r.status_code, 403)

    def test_403_para_nao_membro(self):
        outsider = get_user_model().objects.create_user(
            email="out@exemplo.com", password="x", first_name="Out"
        )
        self.client.force_login(outsider)
        r = self.client.get(self._url())
        self.assertEqual(r.status_code, 403)

    def test_404_para_codigo_inexistente(self):
        self.client.force_login(self.dono)
        r = self.client.get(
            reverse("events:shopping_partial", args=["ZZZ9Z99"])
        )
        self.assertEqual(r.status_code, 404)

    def test_cache_control_no_store(self):
        self.client.force_login(self.dono)
        r = self.client.get(self._url())
        self.assertIn("no-store", r["Cache-Control"])

    def test_nao_e_pagina_completa(self):
        self.client.force_login(self.dono)
        r = self.client.get(self._url())
        body = r.content.decode()
        self.assertNotIn("<html", body)
        self.assertNotIn("<body", body)

    def test_read_only_marca_polling_desabilitado(self):
        self.event.status = Event.Status.CANCELLED
        self.event.save()
        self.client.force_login(self.dono)
        r = self.client.get(self._url())
        self.assertEqual(r.status_code, 200)
        self.assertIn('data-polling-enabled="0"', r.content.decode())

    def test_nao_read_only_marca_polling_habilitado(self):
        self.client.force_login(self.dono)
        r = self.client.get(self._url())
        self.assertIn('data-polling-enabled="1"', r.content.decode())

    def test_partial_inclui_item_criado(self):
        self.client.force_login(self.dono)
        r = self.client.get(self._url())
        self.assertIn("Carne", r.content.decode())

    def test_detalhe_embute_partial(self):
        self.client.force_login(self.dono)
        r = self.client.get(reverse("events:detail", args=[self.event.code]))
        body = r.content.decode()
        self.assertIn('id="shopping-list"', body)
        self.assertIn(reverse("events:shopping_partial", args=[self.event.code]), body)

class MuralModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dono = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )
        cls.event = Event.objects.create(
            title="Festa",
            location="Salão",
            starts_at=timezone.now() + timezone.timedelta(days=3),
            creator=cls.dono,
        )

    def test_author_name_eh_snapshot(self):
        msg = MuralMessage.objects.create(
            event=self.event, author=self.dono, content="oi",
        )
        self.assertEqual(msg.author_name, "Dono")
        # Muda o nome do usuário
        self.dono.first_name = "NovoNome"
        self.dono.save()
        msg.refresh_from_db()
        self.assertEqual(msg.author_name, "Dono")  # snapshot preservado

    def test_edited_at_inicialmente_nulo(self):
        msg = MuralMessage.objects.create(
            event=self.event, author=self.dono, content="oi",
        )
        self.assertIsNone(msg.edited_at)

    def test_autor_delete_vira_null_mas_author_name_persiste(self):
        autor = get_user_model().objects.create_user(
            email="autor@exemplo.com", password="x", first_name="Autor"
        )
        msg = MuralMessage.objects.create(
            event=self.event, author=autor, content="oi",
        )
        autor.delete()
        msg.refresh_from_db()
        self.assertIsNone(msg.author_id)
        self.assertEqual(msg.author_name, "Autor")


class MuralCrudTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dono = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )
        cls.a = get_user_model().objects.create_user(
            email="a@exemplo.com", password="x", first_name="A"
        )
        cls.b = get_user_model().objects.create_user(
            email="b@exemplo.com", password="x", first_name="B"
        )
        cls.event = Event.objects.create(
            title="Festa",
            location="Salão",
            starts_at=timezone.now() + timezone.timedelta(days=3),
            creator=cls.dono,
        )
        for u, role in [
            (cls.dono, Membership.Role.CREATOR),
            (cls.a, Membership.Role.GUEST),
            (cls.b, Membership.Role.GUEST),
        ]:
            Membership.objects.create(
                event=cls.event, user=u, role=role,
                attendance=Membership.Attendance.CONFIRMED,
            )

    def _post_url(self):
        return reverse("events:mural_post", args=[self.event.code])

    def test_guest_posta(self):
        self.client.force_login(self.a)
        r = self.client.post(self._post_url(), {"content": "Olá!"})
        self.assertRedirects(r, reverse("events:detail", args=[self.event.code]))
        msg = MuralMessage.objects.get(event=self.event)
        self.assertEqual(msg.content, "Olá!")
        self.assertEqual(msg.author, self.a)
        self.assertEqual(msg.author_name, "A")

    def test_conteudo_vazio_nao_posta(self):
        self.client.force_login(self.a)
        self.client.post(self._post_url(), {"content": "   "})
        self.assertFalse(MuralMessage.objects.filter(event=self.event).exists())

    def test_conteudo_maior_que_150_nao_posta(self):
        self.client.force_login(self.a)
        self.client.post(self._post_url(), {"content": "x" * 151})
        self.assertFalse(MuralMessage.objects.filter(event=self.event).exists())

    def test_nao_membro_403(self):
        outsider = get_user_model().objects.create_user(
            email="out@exemplo.com", password="x", first_name="Out"
        )
        self.client.force_login(outsider)
        r = self.client.post(self._post_url(), {"content": "oi"})
        self.assertEqual(r.status_code, 403)

    def test_author_edita_a_propria(self):
        msg = MuralMessage.objects.create(
            event=self.event, author=self.a, author_name="A", content="antes",
        )
        self.client.force_login(self.a)
        r = self.client.post(
            reverse("events:mural_edit", args=[self.event.code, msg.id]),
            {"content": "depois"},
        )
        self.assertRedirects(r, reverse("events:detail", args=[self.event.code]))
        msg.refresh_from_db()
        self.assertEqual(msg.content, "depois")
        self.assertIsNotNone(msg.edited_at)

    def test_nao_author_nao_edita(self):
        msg = MuralMessage.objects.create(
            event=self.event, author=self.a, author_name="A", content="antes",
        )
        self.client.force_login(self.b)
        r = self.client.post(
            reverse("events:mural_edit", args=[self.event.code, msg.id]),
            {"content": "hack"},
        )
        self.assertEqual(r.status_code, 403)
        msg.refresh_from_db()
        self.assertEqual(msg.content, "antes")

    def test_author_exclui_a_propria(self):
        msg = MuralMessage.objects.create(
            event=self.event, author=self.a, author_name="A", content="oi",
        )
        self.client.force_login(self.a)
        r = self.client.post(
            reverse("events:mural_delete", args=[self.event.code, msg.id])
        )
        self.assertRedirects(r, reverse("events:detail", args=[self.event.code]))
        self.assertFalse(MuralMessage.objects.filter(id=msg.id).exists())

    def test_nao_author_nao_exclui(self):
        msg = MuralMessage.objects.create(
            event=self.event, author=self.a, author_name="A", content="oi",
        )
        self.client.force_login(self.b)
        r = self.client.post(
            reverse("events:mural_delete", args=[self.event.code, msg.id])
        )
        self.assertEqual(r.status_code, 403)
        self.assertTrue(MuralMessage.objects.filter(id=msg.id).exists())


class MuralReadOnlyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dono = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )
        cls.a = get_user_model().objects.create_user(
            email="a@exemplo.com", password="x", first_name="A"
        )
        cls.event = Event.objects.create(
            title="Festa",
            location="Salão",
            starts_at=timezone.now() + timezone.timedelta(days=3),
            creator=cls.dono,
        )
        for u, role in [
            (cls.dono, Membership.Role.CREATOR),
            (cls.a, Membership.Role.GUEST),
        ]:
            Membership.objects.create(
                event=cls.event, user=u, role=role,
                attendance=Membership.Attendance.CONFIRMED,
            )

    def test_mural_funciona_em_cancelado(self):
        self.event.status = Event.Status.CANCELLED
        self.event.save()
        self.client.force_login(self.a)
        r = self.client.post(
            reverse("events:mural_post", args=[self.event.code]),
            {"content": "mural ainda vivo"},
        )
        self.assertRedirects(r, reverse("events:detail", args=[self.event.code]))
        self.assertTrue(
            MuralMessage.objects.filter(event=self.event, content="mural ainda vivo").exists()
        )

    def test_mural_funciona_em_encerrado(self):
        self.event.starts_at = timezone.now() - timezone.timedelta(days=5)
        self.event.save()
        self.client.force_login(self.a)
        r = self.client.post(
            reverse("events:mural_post", args=[self.event.code]),
            {"content": "mural pós-evento"},
        )
        self.assertRedirects(r, reverse("events:detail", args=[self.event.code]))
        self.assertTrue(
            MuralMessage.objects.filter(event=self.event, content="mural pós-evento").exists()
        )

    def test_edicao_funciona_em_read_only(self):
        self.event.status = Event.Status.CANCELLED
        self.event.save()
        msg = MuralMessage.objects.create(
            event=self.event, author=self.a, author_name="A", content="antes",
        )
        self.client.force_login(self.a)
        r = self.client.post(
            reverse("events:mural_edit", args=[self.event.code, msg.id]),
            {"content": "depois"},
        )
        self.assertRedirects(r, reverse("events:detail", args=[self.event.code]))
        msg.refresh_from_db()
        self.assertEqual(msg.content, "depois")


class MuralPartialTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dono = get_user_model().objects.create_user(
            email="dono@exemplo.com", password="x", first_name="Dono"
        )
        cls.a = get_user_model().objects.create_user(
            email="a@exemplo.com", password="x", first_name="A"
        )
        cls.recusado = get_user_model().objects.create_user(
            email="rec@exemplo.com", password="x", first_name="Rec"
        )
        cls.event = Event.objects.create(
            title="Festa",
            location="Salão",
            starts_at=timezone.now() + timezone.timedelta(days=3),
            creator=cls.dono,
        )
        for u, att in [
            (cls.dono, Membership.Attendance.CONFIRMED),
            (cls.a, Membership.Attendance.CONFIRMED),
            (cls.recusado, Membership.Attendance.DECLINED),
        ]:
            Membership.objects.create(
                event=cls.event, user=u,
                role=Membership.Role.CREATOR if u == cls.dono else Membership.Role.GUEST,
                attendance=att,
            )
        cls.msg = MuralMessage.objects.create(
            event=cls.event, author=cls.a, author_name="A", content="oi",
        )

    def _url(self):
        return reverse("events:mural_partial", args=[self.event.code])

    def test_200_para_convidado(self):
        self.client.force_login(self.a)
        r = self.client.get(self._url())
        self.assertEqual(r.status_code, 200)
        self.assertIn('id="mural"', r.content.decode())

    def test_403_para_declined(self):
        self.client.force_login(self.recusado)
        r = self.client.get(self._url())
        self.assertEqual(r.status_code, 403)

    def test_403_para_nao_membro(self):
        outsider = get_user_model().objects.create_user(
            email="out@exemplo.com", password="x", first_name="Out"
        )
        self.client.force_login(outsider)
        r = self.client.get(self._url())
        self.assertEqual(r.status_code, 403)

    def test_404_para_codigo_inexistente(self):
        self.client.force_login(self.dono)
        r = self.client.get(reverse("events:mural_partial", args=["ZZZ9Z99"]))
        self.assertEqual(r.status_code, 404)

    def test_cache_control_no_store(self):
        self.client.force_login(self.a)
        r = self.client.get(self._url())
        self.assertIn("no-store", r["Cache-Control"])

    def test_nao_e_pagina_completa(self):
        self.client.force_login(self.a)
        r = self.client.get(self._url())
        body = r.content.decode()
        self.assertNotIn("<html", body)
        self.assertNotIn("<body", body)

    def test_partial_mostra_msg(self):
        self.client.force_login(self.a)
        r = self.client.get(self._url())
        self.assertIn("oi", r.content.decode())

    def test_partial_mostra_form_de_post(self):
        self.client.force_login(self.a)
        r = self.client.get(self._url())
        self.assertIn("Publicar", r.content.decode())

    def test_partial_em_read_only_ainda_mostra_form(self):
        self.event.status = Event.Status.CANCELLED
        self.event.save()
        self.client.force_login(self.a)
        r = self.client.get(self._url())
        self.assertIn("Publicar", r.content.decode())

    def test_partial_mostra_editar_so_pro_autor(self):
        # A é o autor
        self.client.force_login(self.a)
        r = self.client.get(self._url())
        self.assertIn("Editar", r.content.decode())

    def test_partial_nao_mostra_editar_pra_outro(self):
        # Dono não é autor
        self.client.force_login(self.dono)
        r = self.client.get(self._url())
        body = r.content.decode()
        # "Editar" não aparece porque dono não é autor
        self.assertNotIn(">Editar<", body)