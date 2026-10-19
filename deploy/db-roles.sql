-- 서비스 DB 계정 konnect_app과 기본 권한(base 명세 6-4절, server.md S3). 지금은 Supabase용이다.
-- Supabase 관리 화면 SQL 편집기(postgres 계정으로 돈다)에서 한 번 돌린다. 마이그레이션도 postgres로 돌린다.
-- 아래 기본 권한은 이 파일을 돌린 계정이 앞으로 만드는 표에만 걸린다. 다른 계정으로 마이그레이션하면 konnect_app이 그 표를 못 읽는다.
-- 교수님 서버용(관리자 계정으로 역할 만들기, 소유 계정 konnect_owner의 기본 권한은 FOR ROLE konnect_owner, 사람 계정 ops_*)은 이사 작업이 더한다.
-- 다시 돌려도 된다. 비밀번호는 이 파일에 넣지 않고 README의 순서대로 psql의 \password로 정한다.

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'konnect_app') THEN
    CREATE ROLE konnect_app LOGIN;
  END IF;
END
$$;

GRANT USAGE ON SCHEMA public TO konnect_app;

-- 이미 있는 표
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO konnect_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO konnect_app;

-- 앞으로 만드는 표. 시퀀스는 적재(collect P9)가 nextval을 직접 부른다.
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO konnect_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO konnect_app;
