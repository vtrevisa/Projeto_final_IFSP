from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone


@override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
class MP6SmokeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            email="teste@exemplo.com",
            password="senhaSegura123",
            first_name="Teste",
        )

    def test_home_redireciona_para_login(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/conta/entrar/", r["Location"])

    def test_pagina_de_login_carrega(self):
        r = self.client.get("/conta/entrar/")
        self.assertEqual(r.status_code, 200)

    def test_login_credenciais_erradas(self):
        r = self.client.post("/conta/entrar/", {
            "email": "teste@exemplo.com",
            "password": "errada",
        })
        self.assertEqual(r.status_code, 200)
        self.assertIn("inválidos", r.content.decode())

    def test_login_correto_redireciona_para_home(self):
        r = self.client.post("/conta/entrar/", {
            "email": "teste@exemplo.com",
            "password": "senhaSegura123",
        })
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/")

    def test_dashboard_logado_mostra_usuario(self):
        self.client.login(email="teste@exemplo.com", password="senhaSegura123")
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertIn("Meus eventos", html)
        self.assertIn("teste@exemplo.com", html)

    def test_404_customizado(self):
        r = self.client.get("/url-que-nao-existe/")
        self.assertEqual(r.status_code, 404)
        self.assertIn("404", r.content.decode())

    def test_403_customizado(self):
        from django.views.defaults import permission_denied
        from django.test import RequestFactory
        rf = RequestFactory()
        req = rf.get("/x/")
        resp = permission_denied(req, Exception("negado"))
        self.assertEqual(resp.status_code, 403)

@override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
class SignupTests(TestCase):
    def test_signup_caminho_feliz_loga_e_redireciona(self):
        r = self.client.post("/conta/cadastro/", {
            "first_name": "Maria",
            "email": "maria@exemplo.com",
            "password1": "senhaSegura456",
            "password2": "senhaSegura456",
        })
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/")
        self.assertTrue(get_user_model().objects.filter(email="maria@exemplo.com").exists())
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Maria", r.content.decode())

    def test_signup_email_duplicado_nao_cria(self):
        get_user_model().objects.create_user(
            email="maria@exemplo.com", password="x", first_name="M",
        )
        r = self.client.post("/conta/cadastro/", {
            "first_name": "Maria",
            "email": "maria@exemplo.com",
            "password1": "senhaSegura456",
            "password2": "senhaSegura456",
        })
        self.assertEqual(r.status_code, 200)
        self.assertEqual(
            get_user_model().objects.filter(email="maria@exemplo.com").count(), 1,
        )

    def test_signup_senhas_diferentes_nao_cria(self):
        r = self.client.post("/conta/cadastro/", {
            "first_name": "Maria",
            "email": "maria@exemplo.com",
            "password1": "senhaSegura456",
            "password2": "senhaDiferente789",
        })
        self.assertEqual(r.status_code, 200)
        self.assertFalse(
            get_user_model().objects.filter(email="maria@exemplo.com").exists(),
        )


@override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
class LogoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            email="teste@exemplo.com", password="senhaSegura123", first_name="Teste",
        )

    def test_logout_por_post_funciona(self):
        self.client.login(email="teste@exemplo.com", password="senhaSegura123")
        r = self.client.post("/conta/sair/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/conta/entrar/", r["Location"])
        r = self.client.get("/")
        self.assertEqual(r.status_code, 302)  # deslogado

    def test_logout_por_get_nao_permitido(self):
        self.client.login(email="teste@exemplo.com", password="senhaSegura123")
        r = self.client.get("/conta/sair/")
        self.assertEqual(r.status_code, 405)

@override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
class DeleteAccountTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            email="user@exemplo.com",
            password="senhaSegura123",
            first_name="User",
        )

    def _url(self):
        from django.urls import reverse
        return reverse("accounts:delete_account")

    def test_sem_login_redireciona(self):
        r = self.client.get(self._url())
        self.assertEqual(r.status_code, 302)
        self.assertIn("/conta/entrar/", r["Location"])

    def test_get_mostra_template(self):
        self.client.login(email="user@exemplo.com", password="senhaSegura123")
        r = self.client.get(self._url())
        self.assertEqual(r.status_code, 200)
        self.assertIn("Excluir", r.content.decode())

    def test_post_apaga_user(self):
        self.client.login(email="user@exemplo.com", password="senhaSegura123")
        r = self.client.post(self._url())
        self.assertRedirects(r, self._url().replace("/excluir/", "/entrar/"))
        self.assertFalse(
            get_user_model().objects.filter(email="user@exemplo.com").exists()
        )

    def test_post_apaga_eventos_criados_em_cascata(self):
        from events.models import Event, MuralMessage, ShoppingItem

        event = Event.objects.create(
            title="X", location="Y",
            starts_at=timezone.now() + timedelta(days=1),
            creator=self.user,
        )
        ShoppingItem.objects.create(
            event=event, created_by=self.user,
            name="Z", quantity=Decimal("1"), unit="un",
        )
        MuralMessage.objects.create(
            event=event, author=self.user, author_name="User", content="oi",
        )

        self.client.login(email="user@exemplo.com", password="senhaSegura123")
        self.client.post(self._url())

        self.assertFalse(Event.objects.filter(id=event.id).exists())
        self.assertFalse(ShoppingItem.objects.filter(event_id=event.id).exists())
        self.assertFalse(MuralMessage.objects.filter(event_id=event.id).exists())

    def test_mensagem_em_evento_de_outro_sobrevive_com_author_null(self):
        from events.models import Event, MuralMessage

        outro = get_user_model().objects.create_user(
            email="outro@exemplo.com", password="x", first_name="Outro",
        )
        event = Event.objects.create(
            title="X", location="Y",
            starts_at=timezone.now() + timedelta(days=1),
            creator=outro,
        )
        msg = MuralMessage.objects.create(
            event=event, author=self.user, author_name="User", content="oi",
        )

        self.client.login(email="user@exemplo.com", password="senhaSegura123")
        self.client.post(self._url())

        msg.refresh_from_db()
        self.assertIsNone(msg.author_id)
        self.assertEqual(msg.author_name, "User")
        self.assertTrue(Event.objects.filter(id=event.id).exists())