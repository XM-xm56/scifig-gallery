-- ============================================================================
-- SciFig 科研画廊 (Academic & Math Modeling Figure Gallery)
-- Supabase / PostgreSQL Schema Migration: 001_init_schema.sql
-- ============================================================================

create extension if not exists pgcrypto;
create extension if not exists vector;

-- 1. Papers / Competition Entries Table
create table if not exists public.papers (
    id uuid primary key default gen_random_uuid(),
    source_category text not null check (source_category in ('conference', 'journal', 'math_modeling')),
    venue text not null,
    venue_year integer not null check (venue_year between 1990 and 2100),
    award_or_track text,
    title text not null,
    authors text[] not null default '{}',
    external_id text unique not null,
    paper_url text not null,
    github_url text,
    license_code text not null default 'copyrighted',
    access_tier text not null check (access_tier in ('open_hd', 'restricted_preview')),
    domains text[] not null default '{}',
    created_at timestamptz not null default now()
);

-- 2. Figures Inspiration Cards Table
create table if not exists public.figures (
    id uuid primary key default gen_random_uuid(),
    paper_id uuid not null references public.papers(id) on delete cascade,
    figure_label text not null,
    figure_type text not null check (
        figure_type in ('motivation', 'architecture', 'flowchart', 'module')
    ),
    layout_topology text not null check (
        layout_topology in (
            'left_to_right',
            'top_to_bottom',
            'dual_branch_compare',
            'center_radial',
            'cyclic_iterative',
            'multi_panel_grid'
        )
    ),
    visual_styles text[] not null default '{}',
    color_palette jsonb not null default '[]'::jsonb,
    color_family text not null check (
        color_family in (
            'blue_orange',
            'academic_blue',
            'morandi',
            'teal_purple',
            'pastel',
            'warm_earth',
            'monochrome'
        )
    ),
    thumb_url text not null,
    hd_url text,
    width integer not null check (width > 0),
    height integer not null check (height > 0),
    caption text not null default '',
    summary_zh text not null default '',
    summary_en text not null default '',
    design_takeaways text[] not null default '{}',
    quality_score smallint not null default 8 check (quality_score between 1 and 10),
    embedding vector(1024),
    status text not null default 'published' check (status in ('published', 'pending', 'takedown')),
    created_at timestamptz not null default now(),
    unique (paper_id, figure_label)
);

-- 3. Copyright Takedown & Author Claim Requests Table
create table if not exists public.takedown_requests (
    id uuid primary key default gen_random_uuid(),
    figure_id uuid references public.figures(id) on delete set null,
    paper_url text not null,
    requester_name text not null,
    requester_email text not null,
    request_type text not null default 'takedown' check (
        request_type in ('takedown', 'claim_open_hd', 'metadata_fix')
    ),
    reason text not null,
    status text not null default 'open' check (status in ('open', 'resolved', 'rejected')),
    created_at timestamptz not null default now()
);

-- ============================================================================
-- Indexes for Multi-Faceted Filtering & Vector Semantic Search
-- ============================================================================
create index if not exists idx_papers_category_venue_year
    on public.papers (source_category, venue, venue_year desc);

create index if not exists idx_papers_domains_gin
    on public.papers using gin (domains);

create index if not exists idx_figures_published_feed
    on public.figures (status, quality_score desc, created_at desc);

create index if not exists idx_figures_facets
    on public.figures (figure_type, layout_topology, color_family)
    where status = 'published';

create index if not exists idx_figures_styles_gin
    on public.figures using gin (visual_styles);

create index if not exists idx_figures_embedding_hnsw
    on public.figures using hnsw (embedding vector_cosine_ops);

-- ============================================================================
-- Safe Public Read View (Enforces Copyright Access Tier at SQL Level)
-- ============================================================================
create or replace view public.public_figures_view as
select
    f.id,
    f.paper_id,
    f.figure_label,
    f.figure_type,
    f.layout_topology,
    f.visual_styles,
    f.color_palette,
    f.color_family,
    f.thumb_url,
    case
        when p.access_tier = 'open_hd' then f.hd_url
        else null
    end as hd_url,
    f.width,
    f.height,
    f.caption,
    f.summary_zh,
    f.summary_en,
    f.design_takeaways,
    f.quality_score,
    f.created_at,
    p.source_category,
    p.venue,
    p.venue_year,
    p.award_or_track,
    p.title as paper_title,
    p.authors as paper_authors,
    p.external_id,
    p.paper_url,
    p.github_url,
    p.license_code,
    p.access_tier,
    p.domains
from public.figures f
inner join public.papers p on p.id = f.paper_id
where f.status = 'published';

-- ============================================================================
-- Semantic Search RPC Function
-- ============================================================================
create or replace function public.match_figures_semantic(
    query_embedding vector(1024),
    match_threshold float default 0.35,
    match_count int default 40,
    filter_category text default null,
    filter_figure_type text default null,
    filter_topology text default null,
    filter_color_family text default null
)
returns table (
    id uuid,
    similarity float
)
language sql stable
as $$
    select
        f.id,
        1 - (f.embedding <=> query_embedding) as similarity
    from public.figures f
    inner join public.papers p on p.id = f.paper_id
    where f.status = 'published'
      and f.embedding is not null
      and 1 - (f.embedding <=> query_embedding) > match_threshold
      and (filter_category is null or p.source_category = filter_category)
      and (filter_figure_type is null or f.figure_type = filter_figure_type)
      and (filter_topology is null or f.layout_topology = filter_topology)
      and (filter_color_family is null or f.color_family = filter_color_family)
    order by f.embedding <=> query_embedding
    limit match_count;
$$;

-- ============================================================================
-- Row Level Security (RLS)
-- ============================================================================
alter table public.papers enable row level security;
alter table public.figures enable row level security;
alter table public.takedown_requests enable row level security;

drop policy if exists "Public can read papers" on public.papers;
create policy "Public can read papers"
    on public.papers for select
    using (true);

drop policy if exists "Public can read published figures" on public.figures;
create policy "Public can read published figures"
    on public.figures for select
    using (status = 'published');

drop policy if exists "Public can submit takedown or claim requests" on public.takedown_requests;
create policy "Public can submit takedown or claim requests"
    on public.takedown_requests for insert
    with check (true);
