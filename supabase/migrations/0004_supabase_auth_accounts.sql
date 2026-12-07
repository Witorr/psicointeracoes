-- Connect Supabase Auth identities to the encrypted application profiles.
-- Existing records remain intact and can be matched by their email blind index
-- on the first verified sign-in.
ALTER TABLE usuarios
    ADD COLUMN IF NOT EXISTS supabase_auth_id UUID UNIQUE REFERENCES auth.users(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_usuarios_supabase_auth_id
    ON usuarios(supabase_auth_id)
    WHERE supabase_auth_id IS NOT NULL;
