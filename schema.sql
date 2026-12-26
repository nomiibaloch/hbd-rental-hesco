BEGIN;
CREATE SCHEMA IF NOT EXISTS hbd;
REVOKE ALL ON SCHEMA hbd FROM PUBLIC;
CREATE TABLE IF NOT EXISTS hbd.users (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 username text NOT NULL UNIQUE CHECK(username ~ '^[a-z0-9_.-]{3,40}$'),
 password_hash text NOT NULL, role text NOT NULL CHECK(role IN ('admin','staff')),
 active boolean NOT NULL DEFAULT true, failures int NOT NULL DEFAULT 0,
 locked_until timestamptz, auth_version int NOT NULL DEFAULT 1,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS hbd.projects (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 name text NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 150)
);
CREATE UNIQUE INDEX IF NOT EXISTS project_name_unique ON hbd.projects(lower(name));
CREATE TABLE IF NOT EXISTS hbd.shops (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 project_id bigint NOT NULL REFERENCES hbd.projects(id),
 shop_no text NOT NULL, floor text NOT NULL DEFAULT '', tenant text NOT NULL,
 phone text NOT NULL DEFAULT '', monthly_rent numeric(14,2) NOT NULL CHECK(monthly_rent>=0),
 start_date date NOT NULL, end_date date CHECK(end_date>=start_date),
 security_deposit numeric(14,2) NOT NULL DEFAULT 0 CHECK(security_deposit>=0),
 has_hesco boolean NOT NULL DEFAULT false, consumer_no text NOT NULL DEFAULT '',
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS shop_no_unique ON hbd.shops(project_id,lower(shop_no));
CREATE TABLE IF NOT EXISTS hbd.entries (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 shop_id bigint NOT NULL REFERENCES hbd.shops(id),
 entry_date date NOT NULL, account text NOT NULL CHECK(account IN ('Rent','HESCO')),
 kind text NOT NULL CHECK(kind IN ('Charge','Payment','Opening')),
 amount numeric(14,2) NOT NULL CHECK(amount>0),
 bill_month date, due_date date, mode text CHECK(mode IN ('Cash','Bank','Other')),
 reference text NOT NULL DEFAULT '', remarks text NOT NULL DEFAULT '',
 created_by bigint NOT NULL REFERENCES hbd.users(id), created_at timestamptz NOT NULL DEFAULT now(),
 voided_at timestamptz, voided_by bigint REFERENCES hbd.users(id), void_reason text,
 CHECK((kind='Payment' AND mode IS NOT NULL AND bill_month IS NULL) OR (kind<>'Payment' AND mode IS NULL)),
 CHECK((kind='Charge' AND bill_month IS NOT NULL AND extract(day from bill_month)=1) OR (kind<>'Charge' AND bill_month IS NULL)),
 CHECK((voided_at IS NULL AND voided_by IS NULL AND void_reason IS NULL) OR (voided_at IS NOT NULL AND voided_by IS NOT NULL AND length(trim(void_reason))>0))
);
CREATE UNIQUE INDEX IF NOT EXISTS one_month_bill ON hbd.entries(shop_id,account,bill_month) WHERE kind='Charge' AND voided_at IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS one_opening ON hbd.entries(shop_id,account) WHERE kind='Opening' AND voided_at IS NULL;
CREATE INDEX IF NOT EXISTS entries_shop_date ON hbd.entries(shop_id,entry_date,id);
CREATE TABLE IF NOT EXISTS hbd.audit (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 actor bigint NOT NULL REFERENCES hbd.users(id), action text NOT NULL,
 details jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
REVOKE ALL ON ALL TABLES IN SCHEMA hbd FROM PUBLIC;
COMMIT;
