# Conexão com Supabase

Administração, Profissional e Cliente usam Supabase Auth no navegador e consultam os dados pela API FastAPI. O navegador recebe somente a URL e uma chave `publishable` (ou `anon` legada); a chave `secret`/`service_role` permanece exclusivamente no backend.

## Preparar o banco e as contas

1. Aplique as migrations `supabase/migrations/0001_initial_schema.sql`, `0002_seed_roles_and_catalog.sql`, `0003_rls_policies.sql`, `0004_supabase_auth_accounts.sql` e `0005_professional_link_requests.sql` no projeto Supabase, em ordem. A migration 0005 identifica a origem dos pedidos de vínculo e garante que a confirmação do paciente e a ativação do vínculo ocorram juntas.
2. Configure `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` (`sb_publishable_...` no frontend), `SUPABASE_SERVICE_ROLE_KEY` (`sb_secret_...` apenas no backend), `FIELD_ENCRYPTION_KEY` e `HASH_PEPPER`. Preserve os valores de criptografia e pepper usados para os registros atuais; não os regenere se já houver dados cifrados.
3. Defina `FRONTEND_BASE_URL` para a origem do site: `http://localhost:3000` no desenvolvimento ou `https://seu-dominio.vercel.app` em produção. No Supabase Dashboard, abra **Authentication → URL Configuration** e inclua `{FRONTEND_BASE_URL}/invite.html` nas Redirect URLs. Configure SMTP de produção para entrega dos convites.
4. Crie o primeiro administrador pelo script abaixo. Depois, use **Usuários & Perfis** no painel Admin para cadastrar pacientes, profissionais e outros administradores. O backend cria/associa a identidade Auth, grava o perfil cifrado e atribui o papel; o navegador não concede papéis. Profissionais começam com situação cadastral `pendente` e só podem atuar após habilitação segundo as regras de negócio.

Profissionais ativos podem convidar novos pacientes em **Pacientes Vinculados** ou solicitar vínculo pelo e-mail de um paciente já cadastrado. O vínculo só libera acesso clínico após a confirmação do paciente na ativação do convite ou no perfil mobile. A administração acompanha os pedidos e pode rejeitá-los; não aprova pedidos iniciados pelo profissional em nome do paciente.
## Criar o primeiro administrador

Não crie manualmente a linha de `administradores` pelo SQL Editor. A tabela `usuarios` guarda e-mail cifrado e um hash cego derivado de `HASH_PEPPER`; o perfil também precisa ser associado ao UUID do Supabase Auth. O script interativo faz essas operações pelo backend, envia o convite e bloqueia a execução se já existir um perfil administrador.

1. Confirme que as migrations 0001 a 0005 foram aplicadas.
2. Preencha `backend/.env` com as configurações descritas acima. Use os valores persistentes já adotados pela aplicação.
3. No PowerShell:

   ```powershell
   cd backend
   .\.venv\Scripts\python.exe scripts\bootstrap_first_admin.py
   ```

4. Informe o nome e o e-mail. O script cria o perfil operacional e envia um convite (ou associa uma identidade Auth existente). Não imprime nem envia chaves ao navegador.
5. Abra o link recebido, defina a senha em `/invite.html`.

Se o convite não chegar, confira SMTP e a Redirect URL autorizada no Supabase. Execute o bootstrap apenas em um ambiente confiável que tenha acesso à `SUPABASE_SERVICE_ROLE_KEY`; nunca coloque essa chave no frontend ou no Vercel.

Não execute `backend/scripts/seed_supabase_users.py` em produção: ele cria registros de exemplo.

## Desenvolvimento local

- Inicie o backend FastAPI na porta 8000 e sirva as páginas na porta 3000.
- Preencha `backend/.env` a partir de `backend/.env.example`.
- `CORS_ORIGINS` deve listar, separados por vírgula, os endereços exatos que servem os portais.

## Vercel

O projeto web é estático; a API FastAPI precisa estar publicada em um serviço acessível por HTTPS. Defina `window.ALENTO_API_BASE_URL` em `shared/runtime-config.js` para `https://<api-publica>/api/v1` e inclua o domínio Vercel em `CORS_ORIGINS` no backend. Sem uma API publicada, os portais não conseguem ler ou gravar os dados.

Nunca coloque `SUPABASE_SERVICE_ROLE_KEY`, `FIELD_ENCRYPTION_KEY` ou `HASH_PEPPER` nos arquivos servidos pelo Vercel.

## Rotação de chave

Se uma chave `sb_secret_...` ou `service_role` foi configurada em `SUPABASE_ANON_KEY`, considere-a exposta: crie uma nova chave secret no painel Supabase em **Settings → API Keys**, atualize `SUPABASE_SERVICE_ROLE_KEY` no ambiente do backend e retire a chave antiga após atualizar os serviços. Configure separadamente `SUPABASE_PUBLISHABLE_KEY` com a chave `sb_publishable_...`. Consulte o procedimento oficial de [rotação de chave comprometida](https://supabase.com/docs/guides/security/rotate-leaked-api-keys).
