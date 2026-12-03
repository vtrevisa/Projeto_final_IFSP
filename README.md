# App de Eventos em Grupo

Planejamento de eventos com lista de compras compartilhada, mural e confirmação de presença.

## Requisitos

- Python 3.12+
- Django 6.1.3

## Rodar

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Acesse `http://127.0.0` e faça login com o email cadastrado no `createsuperuser`.

## Testes

```bash
python manage.py test accounts events
```

## Funcionalidades

- Login por email (sem username)
- Cadastro, logout e exclusão de conta
- Criação de eventos com código único no padrão `LLLNLNN` (ex.: `ABC1D23`)
- Entrada em evento por convite (email) ou por código
- Presença: confirmado / pendente / recusado
- Lista de compras com atribuição compartilhada e polling de 5s
- Mural cronológico (150 caracteres por mensagem) com polling de 5s
- Evento cancelado/encerrado vira read-only (exceto o mural, que continua aberto)

## Avisos

- `SECRET_KEY` está hardcoded em `config/settings.py` — em produção, sobrescrever via variável de ambiente.
- Envio de email usa `console.EmailBackend` (Django 6.1, formato MAILERS). Nenhum email real é enviado — convites são apenas notificações in-app.
- Banco de dados: SQLite (dev). `db.sqlite3` está no `.gitignore`.
- A lista de compras e o mural usam polling de 5s via `fetch`. Sem WebSocket no MVP.

## Estrutura

```text
config/       # settings, urls raiz, handlers 403/404
accounts/     # User custom (email como login) + signup/login/logout/delete
events/       # Event, Membership, Notification, ShoppingItem, MuralMessage
templates/    # base + 403/404
```

## Roadmap

- [x] MVP funcional (Fases 1–6)
- [ ] Deploy (Vercel) — opcional

---

## Verificação

### a) `check`

```bash
python manage.py check
```

Esperado: `System check identified no issues (0 silenced).`

### b) Testes

```bash
python manage.py test accounts events -v 2
```

Esperado: `135 + 5 = 140` testes ok, terminando em `OK`.

### c) Teste manual — excluir conta

1. Crie um usuário novo (não use o superuser).
2. Logue, crie um evento, adicione 1 item à lista, poste 1 mensagem no mural, e confirme um convite (se quiser cobrir mais cascata).
3. Saia. Logue de novo com esse usuário → na navbar, clique em **Excluir conta** (link cinza ao lado de Sair).
4. A tela de confirmação deve mostrar o email e os avisos.
5. Clique em **Sim, excluir permanentemente** → volta para `/conta/entrar/`.
6. Tente logar de novo com esse email → `"Email ou senha inválidos"`.
7. Do outro usuário (superuser), abra `/admin/events/event/` → confirme que o evento do usuário apagado sumiu.

### d) Teste manual — itens com estado visual

1. Crie evento, adicione item com `quantity=10`.
2. Como guest, atribua `12` → aviso amarelo aparece.
3. Volte ao detalhe → o item deve ter fundo âmbar (`data-state="over"`).
4. Marque como comprado → item esmaece (`data-state="purchased"`).
5. Desmarque → volta ao normal.
