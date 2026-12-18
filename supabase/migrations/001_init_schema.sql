-- 001_init_schema.sql: Schema for Can Tho IT Jobs Crawler & Analytics

create extension if not exists pgcrypto;

-- 1. Crawl run logs
create table if not exists public.crawl_runs (
    id uuid primary key default gen_random_uuid(),
    source text not null,
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    status text not null check (status in ('running', 'success', 'failed')),
    jobs_fetched int not null default 0,
    jobs_new int not null default 0,
    jobs_updated int not null default 0,
    error_message text
);

-- 2. Raw scraped payloads
create table if not exists public.raw_jobs (
    id uuid primary key default gen_random_uuid(),
    run_id uuid references public.crawl_runs(id) on delete set null,
    source text not null,
    source_job_id text not null,
    job_url text not null,
    raw_payload jsonb not null default '{}'::jsonb,
    crawled_at timestamptz not null default now(),
    unique (source, source_job_id)
);

-- 3. Normalized & deduplicated IT jobs
create table if not exists public.jobs (
    id uuid primary key default gen_random_uuid(),
    dedupe_hash text not null unique,
    first_seen_at timestamptz not null default now(),
    last_seen_at timestamptz not null default now(),
    is_active boolean not null default true,
    posted_at date,
    deadline_at date,
    title text not null,
    title_norm text not null,
    company_name text not null,
    company_norm text not null,
    district text,
    location_raw text not null default '',
    work_mode text not null check (work_mode in ('onsite', 'hybrid', 'remote')),
    role_category text not null,
    level text not null,
    skills text[] not null default '{}'::text[],
    exp_years_min numeric,
    salary_raw text not null default '',
    salary_min_vnd bigint,
    salary_max_vnd bigint,
    is_negotiable boolean not null default true,
    primary_source text not null,
    source_urls jsonb not null default '{}'::jsonb,
    description_text text not null default ''
);

create index if not exists idx_jobs_active on public.jobs (is_active);
create index if not exists idx_jobs_role_category on public.jobs (role_category);
create index if not exists idx_jobs_work_mode on public.jobs (work_mode);
create index if not exists idx_jobs_first_seen_at on public.jobs (first_seen_at desc);

-- 4. Dashboard summary views
create or replace view public.v_jobs_summary as
select
    count(*) filter (where is_active) as total_active,
    count(*) filter (where first_seen_at >= now() - interval '7 days') as new_7d,
    count(*) filter (where first_seen_at >= now() - interval '30 days') as new_30d,
    count(distinct company_norm) filter (where is_active) as active_companies,
    percentile_cont(0.5) within group (
        order by coalesce((salary_min_vnd + salary_max_vnd) / 2.0, salary_min_vnd, salary_max_vnd)
    ) filter (where salary_min_vnd is not null or salary_max_vnd is not null) as median_salary_vnd,
    round(
        100.0 * count(*) filter (where not is_negotiable and (salary_min_vnd is not null or salary_max_vnd is not null))
        / nullif(count(*), 0),
        1
    ) as disclosed_salary_pct
from public.jobs;

create or replace view public.v_skill_stats as
select
    skill,
    count(*) as job_count,
    percentile_cont(0.5) within group (
        order by coalesce((salary_min_vnd + salary_max_vnd) / 2.0, salary_min_vnd, salary_max_vnd)
    ) filter (where salary_min_vnd is not null or salary_max_vnd is not null) as median_salary_vnd
from public.jobs, unnest(skills) as skill
group by skill
order by job_count desc;

create or replace view public.v_company_stats as
select
    company_name,
    count(*) as job_count,
    array_agg(distinct role_category) as role_categories,
    percentile_cont(0.5) within group (
        order by coalesce((salary_min_vnd + salary_max_vnd) / 2.0, salary_min_vnd, salary_max_vnd)
    ) filter (where salary_min_vnd is not null or salary_max_vnd is not null) as median_salary_vnd
from public.jobs
group by company_name
order by job_count desc;

-- 5. Row Level Security (public read-only for dashboard; service_role bypasses RLS)
alter table public.crawl_runs enable row level security;
alter table public.raw_jobs enable row level security;
alter table public.jobs enable row level security;

drop policy if exists "Allow anon read jobs" on public.jobs;
create policy "Allow anon read jobs"
    on public.jobs
    for select
    to anon, authenticated
    using (true);

drop policy if exists "Allow anon read crawl_runs" on public.crawl_runs;
create policy "Allow anon read crawl_runs"
    on public.crawl_runs
    for select
    to anon, authenticated
    using (true);
