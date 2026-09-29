-- Customer commercial authority lives outside tenant ADMIN. Only maintenance enrolls
-- accounts, binds Paddle customers or grants the explicit platform-owner exemption.
CREATE TABLE private.billing_plans (
 version int PRIMARY KEY CHECK(version>0), monthly_price_cents int NOT NULL CHECK(monthly_price_cents=4900),
 currency text NOT NULL CHECK(currency='USD'), free_carousels int NOT NULL CHECK(free_carousels BETWEEN 0 AND 10),
 free_video_seconds int NOT NULL CHECK(free_video_seconds BETWEEN 1 AND 15),
 paid_carousels int NOT NULL CHECK(paid_carousels BETWEEN 1 AND 10),
 paid_videos int NOT NULL CHECK(paid_videos BETWEEN 1 AND 10),
 paid_video_seconds int NOT NULL CHECK(paid_video_seconds BETWEEN 1 AND 30),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
INSERT INTO private.billing_plans VALUES(1,4900,'USD',3,15,10,10,30,clock_timestamp());
CREATE TABLE private.billing_accounts (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), owner_principal_id uuid NOT NULL UNIQUE REFERENCES public.principals,
 plan_version int NOT NULL DEFAULT 1 REFERENCES private.billing_plans,
 environment text NOT NULL DEFAULT 'live' CHECK(environment IN ('sandbox','live')),
 owner_exempt boolean NOT NULL DEFAULT false, exemption_reason text,
 payment_review_required boolean NOT NULL DEFAULT false,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 CHECK(NOT owner_exempt OR length(btrim(exemption_reason)) BETWEEN 10 AND 1000), UNIQUE(id,environment)
);
CREATE TABLE private.billing_tenants (
 tenant_id uuid PRIMARY KEY REFERENCES public.tenants,
 account_id uuid NOT NULL REFERENCES private.billing_accounts,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE(account_id,tenant_id)
);
CREATE TABLE private.billing_provider_config (
 environment text PRIMARY KEY CHECK(environment IN ('sandbox','live')),
 price_id text NOT NULL CHECK(price_id ~ '^pri_[a-z0-9]{26}$'),
 webhook_secret text NOT NULL CHECK(length(webhook_secret)>=20),
 enabled boolean NOT NULL DEFAULT false,
 catalog_checked_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE private.billing_customers (
 environment text NOT NULL CHECK(environment IN ('sandbox','live')),
 customer_id text NOT NULL CHECK(customer_id ~ '^ctm_[a-z0-9]{26}$'),
 account_id uuid NOT NULL REFERENCES private.billing_accounts,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(environment,customer_id), UNIQUE(environment,account_id),
 FOREIGN KEY(account_id,environment) REFERENCES private.billing_accounts(id,environment)
);
CREATE TABLE private.billing_subscriptions (
 id text PRIMARY KEY CHECK(id ~ '^sub_[a-z0-9]{26}$'),
 account_id uuid NOT NULL REFERENCES private.billing_accounts,
 environment text NOT NULL CHECK(environment IN ('sandbox','live')),
 customer_id text NOT NULL, price_id text NOT NULL,
 status text NOT NULL CHECK(status IN ('active','past_due','paused','canceled','trialing','CONFLICT')),
 quantity int NOT NULL CHECK(quantity BETWEEN 1 AND 100),
 period_start timestamptz, period_end timestamptz,
 event_at timestamptz NOT NULL, event_hash text NOT NULL, event_id text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 FOREIGN KEY(environment,customer_id) REFERENCES private.billing_customers,
 FOREIGN KEY(account_id,environment) REFERENCES private.billing_accounts(id,environment),
 CHECK((period_start IS NULL)=(period_end IS NULL)), CHECK(period_end>period_start), UNIQUE(account_id,id)
);
CREATE TABLE private.billing_events (
 environment text NOT NULL CHECK(environment IN ('sandbox','live')), event_id text NOT NULL,
 event_type text NOT NULL, occurred_at timestamptz NOT NULL,
 body_hash text NOT NULL, payload jsonb NOT NULL, account_id uuid REFERENCES private.billing_accounts,
 outcome text NOT NULL CHECK(outcome IN ('APPLIED','STALE','IGNORED','CONFLICT')),
 received_at timestamptz NOT NULL DEFAULT clock_timestamp(), PRIMARY KEY(environment,event_id)
);
CREATE TABLE private.billing_slots (
 account_id uuid NOT NULL, tenant_id uuid NOT NULL, influencer_id uuid NOT NULL,
 plan text NOT NULL CHECK(plan IN ('FREE','PAID','OWNER')), subscription_id text,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(tenant_id,influencer_id),
 FOREIGN KEY(account_id,tenant_id) REFERENCES private.billing_tenants(account_id,tenant_id),
 FOREIGN KEY(tenant_id,influencer_id) REFERENCES public.influencers(tenant_id,id),
 FOREIGN KEY(account_id,subscription_id) REFERENCES private.billing_subscriptions(account_id,id),
 CHECK((plan='PAID')=(subscription_id IS NOT NULL))
);
CREATE UNIQUE INDEX one_free_influencer_per_account ON private.billing_slots(account_id) WHERE plan='FREE';
CREATE TABLE private.billing_usage (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), account_id uuid NOT NULL,
 tenant_id uuid NOT NULL, influencer_id uuid NOT NULL,
 kind text NOT NULL CHECK(kind IN ('CAROUSEL','VIDEO')), operation_id uuid NOT NULL,
 status text NOT NULL CHECK(status IN ('RESERVED','SETTLED','RELEASED','UNKNOWN_OUTCOME')),
 period_start timestamptz NOT NULL, period_end timestamptz NOT NULL,
 lifetime_trial boolean NOT NULL DEFAULT false, duration_limit int,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,kind,operation_id), FOREIGN KEY(account_id,tenant_id) REFERENCES private.billing_tenants(account_id,tenant_id),
 FOREIGN KEY(tenant_id,influencer_id) REFERENCES private.billing_slots(tenant_id,influencer_id),
 CHECK(period_end>period_start), CHECK(NOT lifetime_trial OR kind='VIDEO')
);
CREATE TABLE private.billing_audit (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), account_id uuid NOT NULL REFERENCES private.billing_accounts,
 tenant_id uuid REFERENCES public.tenants, actor_id uuid REFERENCES public.principals,
 event_type text NOT NULL, details jsonb NOT NULL DEFAULT '{}', created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE private.billing_checkouts (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), account_id uuid NOT NULL,
 tenant_id uuid NOT NULL, created_by uuid NOT NULL REFERENCES public.principals,
 idempotency_key text NOT NULL CHECK(length(idempotency_key) BETWEEN 1 AND 128),
 environment text NOT NULL, customer_id text NOT NULL, price_id text NOT NULL,
 status text NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING','READY','COMPLETED','UNKNOWN_OUTCOME','FAILED')),
 transaction_id text, checkout_url text,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(account_id,idempotency_key), FOREIGN KEY(account_id,tenant_id) REFERENCES private.billing_tenants(account_id,tenant_id),
 FOREIGN KEY(environment,customer_id) REFERENCES private.billing_customers,
 CHECK((status IN ('READY','COMPLETED'))=(transaction_id IS NOT NULL AND checkout_url IS NOT NULL))
);
CREATE TRIGGER immutable_billing_plan BEFORE UPDATE OR DELETE ON private.billing_plans FOR EACH ROW EXECUTE FUNCTION public.immutable_record();
CREATE TRIGGER immutable_billing_event BEFORE UPDATE OR DELETE ON private.billing_events FOR EACH ROW EXECUTE FUNCTION public.immutable_record();
CREATE TRIGGER immutable_billing_audit BEFORE UPDATE OR DELETE ON private.billing_audit FOR EACH ROW EXECUTE FUNCTION public.immutable_record();
CREATE TRIGGER immutable_billing_slot BEFORE UPDATE OR DELETE ON private.billing_slots FOR EACH ROW EXECUTE FUNCTION public.immutable_record();

-- Rollout is explicit. Unenrolled internal workspaces are never shown as customer
-- plans or owner-exempt. Customer enrollment requires the maintenance identity.
CREATE FUNCTION private.billing_assign_slot(tid uuid, iid uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE aid uuid; a private.billing_accounts; sub private.billing_subscriptions; selected text;
BEGIN
 SELECT account_id INTO aid FROM private.billing_tenants WHERE tenant_id=tid;
 IF aid IS NULL THEN RETURN; END IF;
 SELECT * INTO a FROM private.billing_accounts WHERE id=aid FOR UPDATE;
 IF EXISTS(SELECT 1 FROM private.billing_slots WHERE tenant_id=tid AND influencer_id=iid) THEN RETURN; END IF;
 IF a.owner_exempt THEN selected:='OWNER';
 ELSIF NOT EXISTS(SELECT 1 FROM private.billing_slots WHERE account_id=aid AND plan='FREE') THEN selected:='FREE';
 ELSE
  IF a.payment_review_required THEN RAISE EXCEPTION 'Payment review required' USING ERRCODE='23514'; END IF;
  SELECT s.* INTO sub FROM private.billing_subscriptions s WHERE s.account_id=aid AND s.environment=a.environment AND s.status='active'
   AND s.period_start<=clock_timestamp() AND s.period_end>clock_timestamp()
   AND s.quantity>(SELECT count(*) FROM private.billing_slots x WHERE x.subscription_id=s.id)
   ORDER BY s.created_at,s.id LIMIT 1;
  IF sub.id IS NULL THEN RAISE EXCEPTION 'Paid influencer subscription required' USING ERRCODE='23514'; END IF;
  selected:='PAID';
 END IF;
 INSERT INTO private.billing_slots(account_id,tenant_id,influencer_id,plan,subscription_id) VALUES(aid,tid,iid,selected,sub.id);
 INSERT INTO private.billing_audit(account_id,tenant_id,actor_id,event_type,details)
 VALUES(aid,tid,public.context_principal(),'SLOT_ASSIGNED',jsonb_build_object('influencer_id',iid,'plan',selected));
END $$;

CREATE FUNCTION private.billing_influencer_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
 SET search_path=pg_catalog,public AS $$ BEGIN PERFORM private.billing_assign_slot(NEW.tenant_id,NEW.id); RETURN NEW; END $$;
CREATE TRIGGER billing_influencer_guard AFTER INSERT ON public.influencers FOR EACH ROW EXECUTE FUNCTION private.billing_influencer_guard();

CREATE FUNCTION private.billing_reserve(tid uuid,iid uuid,usage_kind text,operation uuid) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE aid uuid; a private.billing_accounts; s private.billing_slots; sub private.billing_subscriptions;
 p private.billing_plans; u private.billing_usage; starts timestamptz; ends timestamptz; allowed int; used int;
 trial boolean:=false; duration int; result uuid;
BEGIN
 SELECT account_id INTO aid FROM private.billing_tenants WHERE tenant_id=tid;
 IF aid IS NULL THEN RETURN NULL; END IF;
 SELECT * INTO a FROM private.billing_accounts WHERE id=aid FOR UPDATE;
 SELECT * INTO s FROM private.billing_slots WHERE tenant_id=tid AND influencer_id=iid;
 IF s.influencer_id IS NULL THEN RAISE EXCEPTION 'Influencer entitlement required' USING ERRCODE='23514'; END IF;
 SELECT * INTO p FROM private.billing_plans WHERE version=a.plan_version;
 starts:=date_trunc('month',clock_timestamp() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'; ends:=((starts AT TIME ZONE 'UTC')+interval '1 month') AT TIME ZONE 'UTC';
 IF a.owner_exempt THEN allowed:=2147483647;
 ELSIF s.plan='PAID' THEN
  IF a.payment_review_required THEN RAISE EXCEPTION 'Payment review required' USING ERRCODE='23514'; END IF;
  SELECT * INTO sub FROM private.billing_subscriptions WHERE id=s.subscription_id;
  IF sub.status IS DISTINCT FROM 'active' OR sub.environment IS DISTINCT FROM a.environment OR sub.period_start>clock_timestamp() OR sub.period_end<=clock_timestamp()
   OR sub.period_start IS NULL THEN RAISE EXCEPTION 'Active paid period required' USING ERRCODE='23514'; END IF;
  -- A quantity downgrade deactivates newest seats deterministically; no implicit free conversion.
  IF (SELECT count(*) FROM private.billing_slots x WHERE x.subscription_id=sub.id AND
     (x.created_at,x.influencer_id)<=(s.created_at,s.influencer_id))>sub.quantity THEN
   RAISE EXCEPTION 'Influencer seat is no longer subscribed' USING ERRCODE='23514'; END IF;
  starts:=sub.period_start; ends:=sub.period_end;
  allowed:=CASE usage_kind WHEN 'VIDEO' THEN p.paid_videos ELSE p.paid_carousels END;
  duration:=CASE WHEN usage_kind='VIDEO' THEN p.paid_video_seconds END;
 ELSE
  allowed:=CASE usage_kind WHEN 'VIDEO' THEN 1 ELSE p.free_carousels END;
  trial:=usage_kind='VIDEO'; duration:=CASE WHEN trial THEN p.free_video_seconds END;
 END IF;
 SELECT * INTO u FROM private.billing_usage WHERE tenant_id=tid AND kind=usage_kind AND operation_id=operation;
 IF u.id IS NOT NULL THEN
  IF u.influencer_id<>iid THEN RAISE EXCEPTION 'Usage lineage conflict' USING ERRCODE='23514'; END IF;
  IF u.status IN ('RESERVED','SETTLED') THEN RETURN u.id; END IF;
  IF u.status<>'RELEASED' OR usage_kind<>'CAROUSEL' THEN
   RAISE EXCEPTION 'Uncertain or terminal generation cannot be replayed' USING ERRCODE='23514'; END IF;
 END IF;
 SELECT count(*) INTO used FROM private.billing_usage x WHERE x.account_id=aid AND x.kind=usage_kind
 AND x.status IN ('RESERVED','SETTLED','UNKNOWN_OUTCOME')
 AND (CASE WHEN trial THEN x.lifetime_trial ELSE x.influencer_id=iid AND x.period_start=starts END);
 IF used>=allowed THEN RAISE EXCEPTION 'Content allowance exhausted' USING ERRCODE='23514'; END IF;
 IF u.id IS NOT NULL THEN
  UPDATE private.billing_usage SET status='RESERVED',period_start=starts,period_end=ends,duration_limit=duration,
   updated_at=clock_timestamp() WHERE id=u.id RETURNING id INTO result;
 ELSE
  INSERT INTO private.billing_usage(account_id,tenant_id,influencer_id,kind,operation_id,status,period_start,period_end,lifetime_trial,duration_limit)
  VALUES(aid,tid,iid,usage_kind,operation,'RESERVED',starts,ends,trial,duration) RETURNING id INTO result;
 END IF;
 INSERT INTO private.billing_audit(account_id,tenant_id,actor_id,event_type,details)
 VALUES(aid,tid,public.context_principal(),CASE WHEN u.id IS NULL THEN 'USAGE_RESERVED' ELSE 'USAGE_RE_RESERVED' END,
  jsonb_build_object('usage_id',result,'kind',usage_kind,'period_start',starts,'period_end',ends));
 RETURN result;
END $$;

CREATE FUNCTION private.billing_finish(tid uuid,usage_kind text,operation uuid,next_status text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE aid uuid; u private.billing_usage;
BEGIN
 SELECT account_id INTO aid FROM private.billing_tenants WHERE tenant_id=tid;
 IF aid IS NULL THEN RETURN; END IF;
 PERFORM 1 FROM private.billing_accounts WHERE id=aid FOR UPDATE;
 SELECT * INTO u FROM private.billing_usage WHERE tenant_id=tid AND kind=usage_kind AND operation_id=operation FOR UPDATE;
 IF u.id IS NULL OR u.status=next_status OR u.status='SETTLED' THEN RETURN; END IF;
 IF u.status<>'RESERVED' OR next_status NOT IN ('SETTLED','RELEASED','UNKNOWN_OUTCOME') THEN
  RAISE EXCEPTION 'Usage reconciliation requires maintenance' USING ERRCODE='23514'; END IF;
 UPDATE private.billing_usage SET status=next_status,updated_at=clock_timestamp() WHERE id=u.id;
 INSERT INTO private.billing_audit(account_id,tenant_id,actor_id,event_type,details)
 VALUES(aid,tid,public.context_principal(),'USAGE_'||next_status,jsonb_build_object('usage_id',u.id));
END $$;

CREATE FUNCTION private.billing_workflow_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
 SET search_path=pg_catalog,public AS $$
BEGIN
 IF NEW.state IN ('RESEARCHING','CONTENT_GENERATING') THEN
  PERFORM private.billing_reserve(NEW.tenant_id,NEW.influencer_id,'CAROUSEL',NEW.id);
 ELSIF NEW.state IN ('AWAITING_APPROVAL','APPROVED') THEN
  PERFORM private.billing_finish(NEW.tenant_id,'CAROUSEL',NEW.id,'SETTLED');
 ELSIF NEW.state IN ('BLOCKED','FAILED') THEN
  PERFORM private.billing_finish(NEW.tenant_id,'CAROUSEL',NEW.id,
   CASE WHEN EXISTS(SELECT 1 FROM public.text_ai_attempts WHERE tenant_id=NEW.tenant_id AND workflow_run_id=NEW.id AND status='UNKNOWN_OUTCOME')
   THEN 'UNKNOWN_OUTCOME' ELSE 'RELEASED' END);
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER billing_workflow_guard BEFORE UPDATE OF state ON public.workflow_runs
 FOR EACH ROW WHEN (OLD.state IS DISTINCT FROM NEW.state) EXECUTE FUNCTION private.billing_workflow_guard();

CREATE FUNCTION private.billing_media_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
 SET search_path=pg_catalog,public AS $$
DECLARE r public.media_runs; uid uuid; cap int; measured numeric;
BEGIN
 IF TG_TABLE_NAME='media_jobs' THEN
  SELECT * INTO r FROM public.media_runs WHERE tenant_id=NEW.tenant_id AND id=NEW.media_run_id;
  uid:=private.billing_reserve(r.tenant_id,r.influencer_id,'VIDEO',r.id);
  IF NEW.stage='SPEECH' THEN
   SELECT duration_limit INTO cap FROM private.billing_usage WHERE id=uid;
   -- Conservative preflight bounds paid speech before dispatch; measured audio is
   -- independently checked before avatar generation. This is not a duration claim.
   IF cap IS NOT NULL AND length(r.script->>'text')>cap*10 THEN
    RAISE EXCEPTION 'Script exceeds plan video allowance; shorten narration' USING ERRCODE='23514'; END IF;
  ELSIF NEW.stage IN ('AVATAR_SUBMIT','COMPOSE') THEN
   SELECT duration_limit INTO cap FROM private.billing_usage WHERE tenant_id=r.tenant_id AND kind='VIDEO' AND operation_id=r.id;
   SELECT (result->>'duration_seconds')::numeric INTO measured FROM public.media_jobs
    WHERE tenant_id=r.tenant_id AND media_run_id=r.id AND stage='SPEECH' AND status='SUCCEEDED' ORDER BY attempt DESC LIMIT 1;
   IF cap IS NOT NULL AND (measured IS NULL OR measured>cap) THEN
    RAISE EXCEPTION 'Measured video duration exceeds plan allowance' USING ERRCODE='23514'; END IF;
  END IF;
 ELSE
  IF NEW.status IN ('AWAITING_APPROVAL','APPROVED') THEN
   SELECT duration_limit INTO cap FROM private.billing_usage WHERE tenant_id=NEW.tenant_id AND kind='VIDEO' AND operation_id=NEW.id;
   IF cap IS NOT NULL AND (NEW.manifest->>'duration_seconds')::numeric>cap THEN
    RAISE EXCEPTION 'Final measured video exceeds plan allowance' USING ERRCODE='23514'; END IF;
   PERFORM private.billing_finish(NEW.tenant_id,'VIDEO',NEW.id,'SETTLED');
  ELSIF NEW.status IN ('FAILED','BLOCKED','UNKNOWN_OUTCOME') THEN
   PERFORM private.billing_finish(NEW.tenant_id,'VIDEO',NEW.id,
     CASE WHEN NEW.status='UNKNOWN_OUTCOME' THEN 'UNKNOWN_OUTCOME' ELSE 'RELEASED' END);
  END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER billing_media_job_guard BEFORE INSERT ON public.media_jobs FOR EACH ROW EXECUTE FUNCTION private.billing_media_guard();
CREATE TRIGGER billing_media_result_guard BEFORE UPDATE OF status ON public.media_runs
 FOR EACH ROW WHEN(OLD.status IS DISTINCT FROM NEW.status) EXECUTE FUNCTION private.billing_media_guard();

-- Commercial customers cannot set shared provider prices or increase operating caps.
CREATE FUNCTION private.billing_platform_policy_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
 SET search_path=pg_catalog,public AS $$
BEGIN
 IF session_user='mediaos_runtime' AND EXISTS(SELECT 1 FROM private.billing_tenants t
  JOIN private.billing_accounts a ON a.id=t.account_id WHERE t.tenant_id=NEW.tenant_id AND NOT a.owner_exempt) THEN
  RAISE EXCEPTION 'Platform-maintained provider policy required' USING ERRCODE='42501'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER billing_media_policy_guard BEFORE INSERT ON public.media_spend_policies FOR EACH ROW EXECUTE FUNCTION private.billing_platform_policy_guard();
CREATE TRIGGER billing_media_profile_guard BEFORE INSERT ON public.media_profiles FOR EACH ROW EXECUTE FUNCTION private.billing_platform_policy_guard();
CREATE TRIGGER billing_text_policy_guard BEFORE INSERT ON public.text_ai_policies FOR EACH ROW EXECUTE FUNCTION private.billing_platform_policy_guard();

CREATE FUNCTION private.billing_sandbox_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
 SET search_path=pg_catalog,public AS $$
DECLARE influencer uuid;
BEGIN
 IF EXISTS(SELECT 1 FROM private.billing_tenants t JOIN private.billing_accounts a ON a.id=t.account_id
  WHERE t.tenant_id=NEW.tenant_id AND a.environment='sandbox') THEN
  IF TG_TABLE_NAME='text_ai_attempts' THEN
   RAISE EXCEPTION 'Sandbox billing cannot authorize paid model execution' USING ERRCODE='42501';
  ELSIF NEW.provider NOT IN ('mock','deterministic') THEN
   RAISE EXCEPTION 'Sandbox billing cannot authorize paid provider execution' USING ERRCODE='42501';
  END IF;
 END IF;
 IF TG_TABLE_NAME='text_ai_attempts' OR (TG_TABLE_NAME='skill_runs' AND to_jsonb(NEW)->>'provider'='openai') THEN
  SELECT influencer_id INTO influencer FROM public.workflow_runs WHERE tenant_id=NEW.tenant_id AND id=NEW.workflow_run_id;
  IF influencer IS NOT NULL THEN PERFORM private.billing_reserve(NEW.tenant_id,influencer,'CAROUSEL',NEW.workflow_run_id); END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER billing_sandbox_skill BEFORE INSERT OR UPDATE OF provider ON public.skill_runs FOR EACH ROW EXECUTE FUNCTION private.billing_sandbox_guard();
CREATE TRIGGER billing_sandbox_media BEFORE INSERT ON public.media_jobs FOR EACH ROW EXECUTE FUNCTION private.billing_sandbox_guard();
CREATE TRIGGER billing_sandbox_text BEFORE INSERT ON public.text_ai_attempts FOR EACH ROW EXECUTE FUNCTION private.billing_sandbox_guard();

CREATE FUNCTION private.billing_account_identity_guard() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
BEGIN
 IF NEW.id<>OLD.id OR NEW.owner_principal_id<>OLD.owner_principal_id OR NEW.environment<>OLD.environment THEN
  RAISE EXCEPTION 'Billing account identity and environment are immutable' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER billing_account_identity BEFORE UPDATE ON private.billing_accounts FOR EACH ROW EXECUTE FUNCTION private.billing_account_identity_guard();

CREATE FUNCTION public.billing_summary() RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
 SET search_path=pg_catalog,public AS $$
DECLARE tid uuid:=public.context_tenant(); a private.billing_accounts; items jsonb;
BEGIN
 IF tid IS NULL OR public.context_principal() IS NULL THEN RAISE EXCEPTION 'Authentication required' USING ERRCODE='42501'; END IF;
 SELECT b.* INTO a FROM private.billing_accounts b JOIN private.billing_tenants t ON t.account_id=b.id WHERE t.tenant_id=tid;
 IF a.id IS NULL THEN RETURN jsonb_build_object('status','UNENROLLED','account_id',NULL,'influencers','[]'::jsonb); END IF;
 SELECT coalesce(jsonb_agg(jsonb_build_object('influencer_id',s.influencer_id,'plan',s.plan,
  'active',a.owner_exempt OR s.plan='FREE' OR (NOT a.payment_review_required AND sub.environment=a.environment AND sub.status='active' AND sub.period_start<=clock_timestamp() AND sub.period_end>clock_timestamp()
    AND sub.quantity>=(SELECT count(*) FROM private.billing_slots x WHERE x.subscription_id=sub.id AND (x.created_at,x.influencer_id)<=(s.created_at,s.influencer_id))),
  'carousel_used',(SELECT count(*) FROM private.billing_usage u WHERE u.tenant_id=tid AND u.influencer_id=s.influencer_id AND u.kind='CAROUSEL'
    AND u.status<>'RELEASED' AND u.period_start=CASE WHEN s.plan='PAID' THEN sub.period_start ELSE date_trunc('month',clock_timestamp() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC' END),
  'video_used',(SELECT count(*) FROM private.billing_usage u WHERE u.account_id=a.id AND u.kind='VIDEO' AND u.status<>'RELEASED'
    AND (CASE WHEN s.plan='FREE' THEN u.lifetime_trial ELSE u.influencer_id=s.influencer_id AND u.period_start=coalesce(sub.period_start,date_trunc('month',clock_timestamp() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC') END)),
  'carousel_limit',CASE WHEN a.owner_exempt THEN NULL WHEN s.plan='FREE' THEN p.free_carousels ELSE p.paid_carousels END,
  'video_limit',CASE WHEN a.owner_exempt THEN NULL WHEN s.plan='FREE' THEN 1 ELSE p.paid_videos END,
  'video_seconds',CASE WHEN a.owner_exempt THEN NULL WHEN s.plan='FREE' THEN p.free_video_seconds ELSE p.paid_video_seconds END,
  'resets_at',CASE WHEN s.plan='PAID' THEN sub.period_end ELSE (date_trunc('month',clock_timestamp() AT TIME ZONE 'UTC')+interval '1 month') AT TIME ZONE 'UTC' END
 ) ORDER BY s.created_at,s.influencer_id),'[]'::jsonb) INTO items
 FROM private.billing_slots s JOIN private.billing_plans p ON p.version=a.plan_version
 LEFT JOIN private.billing_subscriptions sub ON sub.id=s.subscription_id WHERE s.tenant_id=tid;
 RETURN jsonb_build_object('status',CASE WHEN a.owner_exempt THEN 'OWNER_EXEMPT' ELSE 'ENROLLED' END,'account_id',a.id,'influencers',items,'environment',a.environment,
  'reason',CASE WHEN a.payment_review_required THEN 'A payment adjustment requires administrator review before further paid generation.' END,
  'plan',(SELECT (to_jsonb(p)-'created_at')||jsonb_build_object('free_video_trial',1) FROM private.billing_plans p WHERE p.version=a.plan_version));
END $$;

-- HMAC proof is checked inside the trusted boundary. Passing invented parsed
-- events through application code cannot grant subscriptions with runtime SQL.
CREATE FUNCTION public.billing_apply_paddle(raw_body text, signature text, provider_environment text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE cfg private.billing_provider_config; stamp text; sig text; expected text; body jsonb; datum jsonb;
 eid text; etype text; event_time timestamptz; bh text; aid uuid; sid text; customer text;
 previous private.billing_subscriptions; previous_event private.billing_events; outcome text:='IGNORED';
 price jsonb; quantity int; starts timestamptz; ends timestamptz; status_name text;
BEGIN
 SELECT * INTO cfg FROM private.billing_provider_config WHERE environment=provider_environment AND enabled;
 IF cfg.environment IS NULL OR raw_body IS NULL OR octet_length(raw_body)>262144 OR signature IS NULL OR length(signature)>1024 THEN
  RAISE EXCEPTION 'Invalid webhook proof' USING ERRCODE='28000'; END IF;
 IF (SELECT count(*) FROM regexp_matches(signature,'(?:^|;)ts=([0-9]{1,12})(?:;|$)','g'))<>1 THEN
  RAISE EXCEPTION 'Invalid webhook timestamp' USING ERRCODE='28000'; END IF;
 stamp:=substring(signature FROM '(?:^|;)ts=([0-9]{1,12})(?:;|$)');
 IF abs(extract(epoch FROM clock_timestamp())-stamp::bigint)>5 THEN RAISE EXCEPTION 'Expired webhook proof' USING ERRCODE='28000'; END IF;
 expected:=encode(public.hmac(convert_to(stamp||':'||raw_body,'UTF8'),convert_to(cfg.webhook_secret,'UTF8'),'sha256'),'hex');
 IF NOT EXISTS(SELECT 1 FROM unnest(string_to_array(signature,';')) part WHERE part='h1='||expected) THEN
  RAISE EXCEPTION 'Invalid webhook proof' USING ERRCODE='28000'; END IF;
 body:=raw_body::jsonb; datum:=body->'data'; eid:=body->>'event_id'; etype:=body->>'event_type';
 event_time:=(body->>'occurred_at')::timestamptz;
 IF eid IS NULL OR eid !~ '^evt_[a-z0-9]{26}$' OR etype IS NULL OR event_time IS NULL OR event_time>clock_timestamp()+interval '5 seconds'
  OR jsonb_typeof(datum) IS DISTINCT FROM 'object' THEN RAISE EXCEPTION 'Invalid provider event' USING ERRCODE='23514'; END IF;
 bh:=encode(public.digest(raw_body,'sha256'),'hex');
 PERFORM pg_advisory_xact_lock(hashtextextended('paddle-event:'||provider_environment||':'||eid,0));
 SELECT * INTO previous_event FROM private.billing_events WHERE environment=provider_environment AND event_id=eid;
 IF previous_event.event_id IS NOT NULL THEN
  -- Paddle event identity differs from delivery notification identity. A signed
  -- redelivery may have a new notification_id or different JSON formatting.
  IF previous_event.event_type<>etype OR previous_event.occurred_at<>event_time
   OR private.visual_hash(previous_event.payload->'data')<>private.visual_hash(datum) THEN
   RAISE EXCEPTION 'Provider event replay conflict' USING ERRCODE='23514'; END IF;
  RETURN 'DUPLICATE';
 END IF;
 customer:=datum->>'customer_id'; sid:=datum->>'id';
 SELECT account_id INTO aid FROM private.billing_customers WHERE environment=provider_environment AND customer_id=customer;
 IF aid IS NOT NULL AND etype IN ('subscription.created','subscription.activated','subscription.updated','subscription.canceled','subscription.paused','subscription.resumed','subscription.past_due','subscription.trialing') THEN
  PERFORM 1 FROM private.billing_accounts WHERE id=aid FOR UPDATE;
  IF sid IS NULL OR sid !~ '^sub_[a-z0-9]{26}$' OR jsonb_typeof(datum->'items') IS DISTINCT FROM 'array'
    OR jsonb_array_length(datum->'items')<>1 THEN RAISE EXCEPTION 'Unexpected subscription contract' USING ERRCODE='23514'; END IF;
  price:=datum->'items'->0->'price'; quantity:=(datum->'items'->0->>'quantity')::int; status_name:=datum->>'status';
  IF price->>'id' IS DISTINCT FROM cfg.price_id OR price->'unit_price'->>'amount' IS DISTINCT FROM '4900'
   OR price->'unit_price'->>'currency_code' IS DISTINCT FROM 'USD' OR price->'billing_cycle'->>'interval' IS DISTINCT FROM 'month'
   OR price->'billing_cycle'->>'frequency' IS DISTINCT FROM '1' OR quantity IS NULL OR quantity NOT BETWEEN 1 AND 100
   OR status_name IS NULL OR status_name NOT IN ('active','past_due','paused','canceled','trialing') THEN
   RAISE EXCEPTION 'Unexpected subscription price or state' USING ERRCODE='23514'; END IF;
  starts:=(datum->'current_billing_period'->>'starts_at')::timestamptz;
  ends:=(datum->'current_billing_period'->>'ends_at')::timestamptz;
  IF (status_name='active' AND (starts IS NULL OR ends IS NULL OR ends<=starts OR ends>starts+interval '32 days')) THEN
   RAISE EXCEPTION 'Active monthly period required' USING ERRCODE='23514'; END IF;
  SELECT * INTO previous FROM private.billing_subscriptions WHERE id=sid FOR UPDATE;
  IF previous.id IS NOT NULL AND (previous.account_id<>aid OR previous.environment<>provider_environment OR previous.customer_id<>customer) THEN
   RAISE EXCEPTION 'Subscription ownership conflict' USING ERRCODE='23514'; END IF;
  outcome:='APPLIED';
  IF previous.id IS NOT NULL AND event_time<previous.event_at THEN outcome:='STALE';
  ELSIF previous.id IS NOT NULL AND event_time=previous.event_at AND previous.event_hash<>private.visual_hash(datum) THEN
   outcome:='CONFLICT'; UPDATE private.billing_subscriptions SET status='CONFLICT',updated_at=clock_timestamp() WHERE id=sid;
  ELSIF previous.status='canceled' AND status_name<>'canceled' THEN
   outcome:='CONFLICT'; -- A canceled Paddle subscription is terminal; a new subscription is required.
  ELSE
   INSERT INTO private.billing_subscriptions(id,account_id,environment,customer_id,price_id,status,quantity,period_start,period_end,event_at,event_hash,event_id)
   VALUES(sid,aid,provider_environment,customer,cfg.price_id,status_name,quantity,starts,ends,event_time,private.visual_hash(datum),eid)
   ON CONFLICT(id) DO UPDATE SET status=excluded.status,quantity=excluded.quantity,period_start=excluded.period_start,
    period_end=excluded.period_end,event_at=excluded.event_at,event_hash=excluded.event_hash,event_id=excluded.event_id,updated_at=clock_timestamp();
   -- Signed subscription activation, with independently bound customer/account and
   -- exact plan, completes the matching checkout. Client checkout callbacks grant nothing.
   IF status_name='active' THEN
    UPDATE private.billing_checkouts SET status='COMPLETED',updated_at=clock_timestamp()
    WHERE account_id=aid AND environment=provider_environment AND customer_id=customer AND status='READY'
      AND id::text=datum->'custom_data'->>'mediaos_checkout_id';
   END IF;
  END IF;
 END IF;
 IF aid IS NOT NULL AND etype IN ('adjustment.created','adjustment.updated')
  AND datum->>'status'='approved' AND datum->>'action' IN ('refund','chargeback','chargeback_warning') THEN
  PERFORM 1 FROM private.billing_accounts WHERE id=aid FOR UPDATE;
  IF EXISTS(SELECT 1 FROM private.billing_subscriptions WHERE account_id=aid AND environment=provider_environment
   AND customer_id=customer AND id=datum->>'subscription_id') THEN
   UPDATE private.billing_accounts SET payment_review_required=true WHERE id=aid;
   outcome:='CONFLICT';
  END IF;
 END IF;
 INSERT INTO private.billing_events(environment,event_id,event_type,occurred_at,body_hash,payload,account_id,outcome)
 VALUES(provider_environment,eid,etype,event_time,bh,body,aid,outcome);
 IF aid IS NOT NULL THEN INSERT INTO private.billing_audit(account_id,event_type,details)
 VALUES(aid,'PADDLE_'||outcome,jsonb_build_object('event_id',eid,'event_type',etype)); END IF;
 RETURN outcome;
END $$;

CREATE FUNCTION public.billing_begin_checkout(request_key text, provider_environment text) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE aid uuid; a private.billing_accounts; c private.billing_checkouts; customer text; cfg private.billing_provider_config;
BEGIN
 IF NOT public.has_role('ADMIN') THEN RAISE EXCEPTION 'Billing account owner required' USING ERRCODE='42501'; END IF;
 SELECT account_id INTO aid FROM private.billing_tenants WHERE tenant_id=public.context_tenant();
 SELECT * INTO a FROM private.billing_accounts WHERE id=aid FOR UPDATE;
 IF a.id IS NULL OR a.owner_principal_id IS DISTINCT FROM public.context_principal() OR a.owner_exempt OR a.payment_review_required OR a.environment IS DISTINCT FROM provider_environment THEN
  RAISE EXCEPTION 'Billing account owner required' USING ERRCODE='42501'; END IF;
 IF request_key IS NULL OR length(request_key) NOT BETWEEN 1 AND 128 THEN RAISE EXCEPTION 'Invalid checkout key' USING ERRCODE='23514'; END IF;
 SELECT * INTO c FROM private.billing_checkouts WHERE account_id=aid AND idempotency_key=request_key;
 IF c.id IS NOT NULL THEN
  IF c.tenant_id<>public.context_tenant() OR c.environment<>provider_environment THEN RAISE EXCEPTION 'Checkout conflict' USING ERRCODE='23505'; END IF;
  RETURN to_jsonb(c)||jsonb_build_object('execute',false);
 END IF;
 SELECT * INTO c FROM private.billing_checkouts WHERE account_id=aid AND status IN ('PENDING','UNKNOWN_OUTCOME','READY')
  ORDER BY created_at,id LIMIT 1;
 IF c.id IS NOT NULL THEN
  -- Reloading loses the browser's tab-local key. Return the existing transaction
  -- without another provider POST, including when the outcome is still uncertain.
  IF c.tenant_id<>public.context_tenant() OR c.environment<>provider_environment THEN
   RAISE EXCEPTION 'Existing checkout belongs to another workspace context' USING ERRCODE='23505'; END IF;
  RETURN to_jsonb(c)||jsonb_build_object('execute',false);
 END IF;
 SELECT * INTO cfg FROM private.billing_provider_config WHERE environment=provider_environment AND enabled AND catalog_checked_at>clock_timestamp()-interval '1 day';
 SELECT customer_id INTO customer FROM private.billing_customers WHERE account_id=aid AND environment=provider_environment;
 IF cfg.environment IS NULL OR customer IS NULL THEN RAISE EXCEPTION 'Billing provider setup required' USING ERRCODE='23514'; END IF;
 INSERT INTO private.billing_checkouts(account_id,tenant_id,created_by,idempotency_key,environment,customer_id,price_id)
 VALUES(aid,public.context_tenant(),public.context_principal(),request_key,provider_environment,customer,cfg.price_id) RETURNING * INTO c;
 RETURN to_jsonb(c)||jsonb_build_object('execute',true);
END $$;

CREATE FUNCTION public.billing_checkout_ready(provider_environment text, expected_price text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT public.has_role('ADMIN') AND EXISTS(
  SELECT 1 FROM private.billing_tenants t JOIN private.billing_accounts a ON a.id=t.account_id
  JOIN private.billing_customers c ON c.account_id=a.id AND c.environment=provider_environment
  JOIN private.billing_provider_config cfg ON cfg.environment=c.environment AND cfg.enabled
  WHERE t.tenant_id=public.context_tenant() AND a.owner_principal_id=public.context_principal()
  AND NOT a.owner_exempt AND NOT a.payment_review_required AND a.environment=provider_environment AND cfg.price_id=expected_price AND cfg.catalog_checked_at>clock_timestamp()-interval '1 day'
 ) $$;

CREATE FUNCTION public.billing_finish_checkout(checkout_id uuid,result_status text,provider_transaction text,provider_url text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE c private.billing_checkouts;
BEGIN
 SELECT * INTO c FROM private.billing_checkouts WHERE tenant_id=public.context_tenant() AND id=checkout_id FOR UPDATE;
 IF c.id IS NULL OR c.created_by IS DISTINCT FROM public.context_principal() OR NOT public.has_role('ADMIN') THEN
  RAISE EXCEPTION 'Checkout not available' USING ERRCODE='42501'; END IF;
 IF c.status<>'PENDING' OR result_status NOT IN ('READY','FAILED','UNKNOWN_OUTCOME')
  OR (result_status='READY' AND (provider_transaction IS NULL OR provider_transaction !~ '^txn_[a-z0-9]{26}$'
   OR provider_url IS NULL OR provider_url !~ '^https://[^[:space:]]+$' OR length(provider_url)>2048))
  OR (result_status<>'READY' AND (provider_transaction IS NOT NULL OR provider_url IS NOT NULL)) THEN
  RAISE EXCEPTION 'Invalid checkout transition' USING ERRCODE='23514'; END IF;
 UPDATE private.billing_checkouts SET status=result_status,transaction_id=provider_transaction,checkout_url=provider_url,updated_at=clock_timestamp() WHERE id=c.id;
END $$;

REVOKE ALL ON ALL TABLES IN SCHEMA private FROM PUBLIC,mediaos_runtime;
REVOKE ALL ON FUNCTION private.billing_assign_slot(uuid,uuid),private.billing_influencer_guard(),
 private.billing_reserve(uuid,uuid,text,uuid),private.billing_finish(uuid,text,uuid,text),private.billing_workflow_guard(),
 private.billing_media_guard(),private.billing_platform_policy_guard(),private.billing_sandbox_guard(),private.billing_account_identity_guard() FROM PUBLIC,mediaos_runtime;
REVOKE ALL ON FUNCTION public.billing_summary(),public.billing_apply_paddle(text,text,text),
 public.billing_begin_checkout(text,text),public.billing_finish_checkout(uuid,text,text,text),public.billing_checkout_ready(text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.billing_summary(),public.billing_apply_paddle(text,text,text),
 public.billing_begin_checkout(text,text),public.billing_finish_checkout(uuid,text,text,text),public.billing_checkout_ready(text,text) TO mediaos_runtime;
