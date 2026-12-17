-- =================================================================
-- MediAI Supabase Migration
-- Run this in your Supabase project:
--   Dashboard → SQL Editor → Paste → Run
-- =================================================================

-- ── 1. profiles ──────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.profiles (
  id          uuid        PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  full_name   text,
  age         int,
  gender      text,
  created_at  timestamptz DEFAULT now()
);
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "profiles_select_own" ON public.profiles;
DROP POLICY IF EXISTS "profiles_insert_own" ON public.profiles;
DROP POLICY IF EXISTS "profiles_update_own" ON public.profiles;
CREATE POLICY "profiles_select_own" ON public.profiles FOR SELECT USING (auth.uid() = id);
CREATE POLICY "profiles_insert_own" ON public.profiles FOR INSERT WITH CHECK (auth.uid() = id);
CREATE POLICY "profiles_update_own" ON public.profiles FOR UPDATE USING (auth.uid() = id);

-- ── 2. assessments ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.assessments (
  id                   bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id              uuid        REFERENCES auth.users(id) ON DELETE CASCADE NOT NULL,
  symptoms             text,
  summary              text,
  risk_level           text,
  possible_conditions  jsonb       DEFAULT '[]'::jsonb,
  follow_up_questions  jsonb       DEFAULT '{}'::jsonb,
  created_at           timestamptz DEFAULT now()
);
ALTER TABLE public.assessments ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "assessments_select_own" ON public.assessments;
DROP POLICY IF EXISTS "assessments_insert_own" ON public.assessments;
CREATE POLICY "assessments_select_own" ON public.assessments FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "assessments_insert_own" ON public.assessments FOR INSERT WITH CHECK (auth.uid() = user_id);

-- ── 3. vitals (IoT sensor readings from ESP32) ───────────────
CREATE TABLE IF NOT EXISTS public.vitals (
  id               bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  device_id        text        NOT NULL DEFAULT 'UNKNOWN',
  heart_rate       int,                                 -- BPM, null if no finger
  spo2             int,                                 -- %, estimated R-ratio
  temperature      float,                               -- Celsius (DS18B20, real)
  source           text        NOT NULL DEFAULT 'unknown',
                               -- 'simulated' : HR/SpO2 are random (software test)
                               -- 'real'      : all readings from physical sensors
                               -- 'unknown'   : firmware did not declare (legacy)
  finger_detected  boolean     DEFAULT false,
  spo2_valid       boolean     DEFAULT false,           -- false = estimate only
  temp_valid       boolean     DEFAULT false,           -- false = sensor error
  alerts           jsonb       DEFAULT '[]'::jsonb,     -- threshold alerts array
  recorded_at      timestamptz DEFAULT now()
);

-- If the table already exists (previous migration run), add the source column safely.
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'public'
      AND table_name   = 'vitals'
      AND column_name  = 'source'
  ) THEN
    ALTER TABLE public.vitals ADD COLUMN source text NOT NULL DEFAULT 'unknown';
  END IF;
END $$;

-- Index for time-series queries
CREATE INDEX IF NOT EXISTS vitals_device_time_idx
  ON public.vitals (device_id, recorded_at DESC);

-- RLS: vitals are written by the backend service_role key (server-side only).
-- Frontend never writes directly to vitals.
-- Allow read access to any authenticated user (hospital monitoring use case).
ALTER TABLE public.vitals ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "vitals_insert_service" ON public.vitals;
DROP POLICY IF EXISTS "vitals_select_authed"  ON public.vitals;
-- Service role bypasses RLS automatically — no INSERT policy needed.
-- Allow any authenticated user to read vitals (dashboard use).
CREATE POLICY "vitals_select_authed" ON public.vitals
  FOR SELECT USING (auth.role() = 'authenticated');

-- ── 4. shared_reports ────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.shared_reports (
  id          bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  token       text        UNIQUE NOT NULL,
  report      jsonb       NOT NULL,
  form        jsonb       NOT NULL,
  created_at  timestamptz DEFAULT now()
);
-- shared_reports are intentionally public (no login needed to read).
-- RLS disabled so the GET /shared/:token endpoint works without auth.
ALTER TABLE public.shared_reports DISABLE ROW LEVEL SECURITY;

-- ── Done ─────────────────────────────────────────────────────
SELECT
  schemaname,
  tablename,
  rowsecurity AS rls_enabled
FROM pg_tables
WHERE schemaname = 'public'
  AND tablename IN ('profiles','assessments','vitals','shared_reports')
ORDER BY tablename;
