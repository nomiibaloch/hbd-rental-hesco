BEGIN;
ALTER TABLE hayat_v4.erp_agreements ADD COLUMN IF NOT EXISTS vacated_on date;
ALTER TABLE hayat_v4.erp_agreements ADD COLUMN IF NOT EXISTS security_deposit numeric(14,2) NOT NULL DEFAULT 0 CHECK (security_deposit >= 0);

CREATE TABLE IF NOT EXISTS hayat_v4.correction_audit (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, actor_id bigint NOT NULL, entity text NOT NULL, entity_id bigint NOT NULL, reason text NOT NULL, before_data jsonb NOT NULL, after_data jsonb NOT NULL, recorded_at timestamptz NOT NULL DEFAULT now());
ALTER TABLE hayat_v4.erp_entries ADD COLUMN IF NOT EXISTS cancelled boolean NOT NULL DEFAULT false;
ALTER TABLE hayat_v4.erp_agreements ADD COLUMN IF NOT EXISTS cancelled boolean NOT NULL DEFAULT false;

ALTER TABLE hayat_v4.erp_agreements ADD COLUMN IF NOT EXISTS maintenance_amount numeric(14,2) NOT NULL DEFAULT 0 CHECK (maintenance_amount>=0), ADD COLUMN IF NOT EXISTS maintenance_auto boolean NOT NULL DEFAULT false, ADD COLUMN IF NOT EXISTS maintenance_day integer CHECK (maintenance_day BETWEEN 1 AND 31), ADD COLUMN IF NOT EXISTS maintenance_start date;
ALTER TABLE hayat_v4.erp_entries ADD COLUMN IF NOT EXISTS receipt_group uuid;
ALTER TABLE hayat_v4.erp_entries DROP CONSTRAINT IF EXISTS erp_entries_account_check;
ALTER TABLE hayat_v4.erp_entries ADD CONSTRAINT erp_entries_account_check CHECK (account IN ('Rent','HESCO','Maintenance','Security Deposit'));
CREATE OR REPLACE FUNCTION hayat_v4.generate_due_maintenance(p_project bigint DEFAULT NULL) RETURNS integer LANGUAGE plpgsql SET search_path=hayat_v4,pg_catalog AS $$
DECLARE n integer; today date := (now() AT TIME ZONE 'Asia/Karachi')::date;
BEGIN
LOCK TABLE erp_entries IN SHARE ROW EXCLUSIVE MODE;
INSERT INTO erp_entries(agreement_id,account,kind,amount,entry_date,reference,created_by)
SELECT a.id,'Maintenance','Charge',calc.amount,dates.due,'Automatic monthly maintenance',a.billing_user
FROM erp_agreements a JOIN units u ON u.id=a.unit_id JOIN floors f ON f.id=u.floor_id
CROSS JOIN LATERAL generate_series(date_trunc('month',greatest(a.start_date,a.maintenance_start)::timestamp),date_trunc('month',today::timestamp),interval '1 month') m(month)
CROSS JOIN LATERAL (SELECT (m.month+interval '1 month - 1 day')::date AS last_day) e
CROSS JOIN LATERAL (SELECT greatest(a.start_date,a.maintenance_start,m.month::date+ (least(coalesce(a.maintenance_day,extract(day from a.start_date)::int),extract(day from e.last_day)::int)-1)) AS due) dates
CROSS JOIN LATERAL (SELECT a.maintenance_amount AS amount) calc
WHERE NOT a.cancelled AND a.maintenance_auto AND a.billing_user IS NOT NULL AND a.maintenance_start IS NOT NULL AND (p_project IS NULL OR f.project_id=p_project)
AND dates.due BETWEEN a.maintenance_start AND today AND (a.end_date IS NULL OR dates.due<=a.end_date) AND calc.amount>0
AND NOT EXISTS (SELECT 1 FROM erp_agreements b WHERE NOT b.cancelled AND b.unit_id=a.unit_id AND b.start_date>a.start_date AND b.start_date<=dates.due)
AND NOT EXISTS (SELECT 1 FROM erp_entries x WHERE x.agreement_id=a.id AND x.account='Maintenance' AND x.kind='Charge' AND x.entry_date>=m.month::date AND x.entry_date<=e.last_day);
GET DIAGNOSTICS n=ROW_COUNT; RETURN n;
END $$;
CREATE OR REPLACE FUNCTION hayat_v4.generate_due_rent(p_project bigint DEFAULT NULL) RETURNS integer LANGUAGE plpgsql SET search_path=hayat_v4,pg_catalog AS $$
DECLARE n integer; today date := (now() AT TIME ZONE 'Asia/Karachi')::date;
BEGIN
LOCK TABLE erp_entries IN SHARE ROW EXCLUSIVE MODE;
INSERT INTO erp_entries(agreement_id,account,kind,amount,entry_date,reference,created_by)
SELECT a.id,'Rent','Charge',calc.amount,dates.due,'Automatic monthly rent',a.billing_user
FROM erp_agreements a JOIN units u ON u.id=a.unit_id JOIN floors f ON f.id=u.floor_id
CROSS JOIN LATERAL generate_series(date_trunc('month',greatest(a.start_date,a.auto_from)::timestamp),date_trunc('month',today::timestamp),interval '1 month') m(month)
CROSS JOIN LATERAL (SELECT (m.month+interval '1 month - 1 day')::date AS last_day) e
CROSS JOIN LATERAL (SELECT greatest(a.start_date,m.month::date+ (least(coalesce(a.due_day,extract(day from a.start_date)::int),extract(day from e.last_day)::int)-1)) AS due) dates
CROSS JOIN LATERAL (SELECT round(a.monthly_rent * CASE WHEN a.prorate_first AND a.start_date>m.month::date THEN (e.last_day-a.start_date+1)::numeric/extract(day from e.last_day) ELSE 1 END,2) AS amount) calc
WHERE NOT a.cancelled AND a.auto_rent AND a.billing_user IS NOT NULL AND a.auto_from IS NOT NULL AND (p_project IS NULL OR f.project_id=p_project)
AND dates.due BETWEEN a.auto_from AND today AND (a.end_date IS NULL OR dates.due<=a.end_date) AND calc.amount>0
AND NOT EXISTS (SELECT 1 FROM erp_agreements b WHERE NOT b.cancelled AND b.unit_id=a.unit_id AND b.start_date>a.start_date AND b.start_date<=dates.due)
AND NOT EXISTS (SELECT 1 FROM erp_entries x WHERE x.agreement_id=a.id AND x.account='Rent' AND x.kind='Charge' AND x.entry_date>=m.month::date AND x.entry_date<=e.last_day);
GET DIAGNOSTICS n=ROW_COUNT; RETURN n + hayat_v4.generate_due_maintenance(p_project);
END $$;
REVOKE ALL ON FUNCTION hayat_v4.generate_due_maintenance(bigint) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION hayat_v4.generate_due_rent(bigint) FROM PUBLIC, anon, authenticated;
COMMIT;
