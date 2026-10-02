-- Tenant ADMIN is a customer's role, not access to platform cost economics.
CREATE FUNCTION public.billing_platform_operator() RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
 SET search_path=pg_catalog,public AS $$
 SELECT public.context_tenant() IS NOT NULL AND public.context_principal() IS NOT NULL
 AND public.has_role('ADMIN') AND EXISTS(
  SELECT 1 FROM private.billing_tenants t JOIN private.billing_accounts a ON a.id=t.account_id
  WHERE t.tenant_id=public.context_tenant() AND a.owner_exempt
  AND a.owner_principal_id=public.context_principal())
$$;
REVOKE ALL ON FUNCTION public.billing_platform_operator() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.billing_platform_operator() TO mediaos_runtime;

-- Keep operator selection of an exact maintenance-imported voice, but do not let
-- another administrator in an exempt workspace author provider policies.
CREATE OR REPLACE FUNCTION private.billing_platform_policy_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
 SET search_path=pg_catalog,public AS $$
BEGIN
 IF session_user='mediaos_runtime'
 AND EXISTS(SELECT 1 FROM private.billing_tenants WHERE tenant_id=NEW.tenant_id)
 AND NOT public.billing_platform_operator() THEN
  IF TG_TABLE_NAME='media_profiles' THEN
   IF private.curated_voice_valid(NEW) THEN RETURN NEW; END IF;
  END IF;
  RAISE EXCEPTION 'Platform-maintained provider policy required' USING ERRCODE='42501';
 END IF;
 RETURN NEW;
END $$;

-- Portrait retail/allowance is not configured yet. Enrolled customers cannot bypass
-- that missing commercial gate through the internal SQL entry points. Maintenance
-- and legacy unenrolled internal fixtures retain their existing internal interfaces.
CREATE FUNCTION private.character_commercial_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
 SET search_path=pg_catalog,public AS $$
BEGIN
 IF (TG_TABLE_NAME='character_runs' AND NEW.mode='GENERATE') THEN
  IF EXISTS(SELECT 1 FROM private.billing_tenants t JOIN private.billing_accounts a ON a.id=t.account_id
   WHERE t.tenant_id=NEW.tenant_id AND NOT a.owner_exempt) THEN
   RAISE EXCEPTION 'A configured customer appearance offer is required' USING ERRCODE='42501';
  END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER customer_commercial_gate BEFORE INSERT ON public.character_runs
 FOR EACH ROW EXECUTE FUNCTION private.character_commercial_guard();

CREATE FUNCTION private.character_job_commercial_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
 SET search_path=pg_catalog,public AS $$
BEGIN
 IF NEW.expected_max_cost>0 AND EXISTS(
  SELECT 1 FROM private.billing_tenants t JOIN private.billing_accounts a ON a.id=t.account_id
  WHERE t.tenant_id=NEW.tenant_id AND NOT a.owner_exempt) THEN
  RAISE EXCEPTION 'A configured customer appearance offer is required' USING ERRCODE='42501';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER customer_commercial_gate BEFORE INSERT ON public.character_jobs
 FOR EACH ROW EXECUTE FUNCTION private.character_job_commercial_guard();

-- Consumer requests pin an opaque included offer, never a provider USD limit.
-- Derive the private reservation inside the same transaction as creation. The
-- policy lock prevents replacing an equal-priced offer between check and commit.
CREATE FUNCTION public.start_customer_character_run(influencer uuid, character_id uuid, visual_id uuid,
 mode_name text, direction_text text, offer uuid, image_manifest jsonb, request_key text,
 correlation uuid) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE r public.character_runs; p public.character_generation_policies; maxcost numeric;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 IF mode_name='UPLOAD' THEN
  IF offer IS NOT NULL THEN RAISE EXCEPTION 'Import never accepts a generation offer' USING ERRCODE='23514'; END IF;
 ELSIF mode_name='GENERATE' THEN
  IF offer IS NULL OR NOT EXISTS(
   SELECT 1 FROM private.billing_tenants t JOIN private.billing_accounts a ON a.id=t.account_id
   WHERE t.tenant_id=public.context_tenant() AND a.owner_exempt) THEN
   RAISE EXCEPTION 'A configured customer appearance offer is required' USING ERRCODE='42501';
  END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended('character-create:'||public.context_tenant()::text||':'||request_key,0));
  SELECT * INTO r FROM public.character_runs WHERE tenant_id=public.context_tenant() AND idempotency_key=request_key;
  IF r.id IS NOT NULL THEN
   IF offer IS DISTINCT FROM r.policy_id THEN RAISE EXCEPTION 'Character offer idempotency conflict' USING ERRCODE='23505'; END IF;
   maxcost:=r.maximum_cost_usd;
  ELSE
   PERFORM pg_advisory_xact_lock(hashtextextended('character-policy:'||public.context_tenant()::text,0));
   SELECT * INTO p FROM public.character_generation_policies WHERE tenant_id=public.context_tenant() ORDER BY version DESC LIMIT 1;
   IF p.id IS NULL OR p.id IS DISTINCT FROM offer THEN RAISE EXCEPTION 'Current appearance offer required' USING ERRCODE='23514'; END IF;
   maxcost:=(p.payload->>'image_usd_per_image')::numeric;
  END IF;
 ELSE
  RAISE EXCEPTION 'Invalid character request' USING ERRCODE='23514';
 END IF;
 RETURN public.start_character_run(influencer,character_id,visual_id,mode_name,direction_text,
  maxcost,image_manifest,request_key,correlation);
END $$;
REVOKE ALL ON FUNCTION public.start_customer_character_run(uuid,uuid,uuid,text,text,uuid,jsonb,text,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.start_customer_character_run(uuid,uuid,uuid,text,text,uuid,jsonb,text,uuid) TO mediaos_runtime;
