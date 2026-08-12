CREATE SCHEMA incident_search;
SET search_path=incident_search,public;

CREATE TABLE incidents(
    incident_id text PRIMARY KEY,
    occurred_at timestamptz NOT NULL,
    service text NOT NULL,
    region text NOT NULL,
    severity integer NOT NULL CHECK(severity BETWEEN 1 AND 5),
    title text NOT NULL,
    tags text NOT NULL,
    body text NOT NULL,
    search_vector tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('english',coalesce(title,'')),'A') ||
        setweight(to_tsvector('english',coalesce(tags,'')),'B') ||
        setweight(to_tsvector('english',coalesce(body,'')),'D')
    ) STORED
);

CREATE TABLE search_requests(
    request_id text PRIMARY KEY,
    queue_owner text NOT NULL,
    required_phrase text NOT NULL,
    concept_group text NOT NULL,
    excluded_term text,
    region text NOT NULL,
    min_severity integer NOT NULL CHECK(min_severity BETWEEN 1 AND 5),
    since_utc timestamptz NOT NULL,
    result_limit integer NOT NULL CHECK(result_limit > 0)
);

CREATE TABLE search_terms(
    concept_group text NOT NULL,
    term text NOT NULL,
    PRIMARY KEY(concept_group,term)
);

CREATE INDEX incidents_search_gin ON incidents USING GIN(search_vector);

CREATE VIEW request_queries AS
SELECT r.*,
       phraseto_tsquery('english',r.required_phrase) AS phrase_query,
       to_tsquery('english',string_agg(plainto_tsquery('english',t.term)::text,' | ' ORDER BY t.term)) AS concept_query,
       CASE WHEN nullif(r.excluded_term,'') IS NULL THEN NULL
            ELSE plainto_tsquery('english',r.excluded_term) END AS excluded_query
FROM search_requests r
JOIN search_terms t ON t.concept_group=r.concept_group
GROUP BY r.request_id,r.queue_owner,r.required_phrase,r.concept_group,r.excluded_term,r.region,r.min_severity,r.since_utc,r.result_limit;

CREATE VIEW search_review AS
SELECT q.request_id,q.queue_owner,i.incident_id,i.occurred_at,i.service,i.region,i.severity,
       true AS phrase_match,
       true AS concept_match,
       (q.excluded_query IS NULL OR NOT i.search_vector @@ q.excluded_query) AS exclusion_clear,
       i.region=q.region AS region_ok,
       i.severity>=q.min_severity AS severity_ok,
       i.occurred_at>=q.since_utc AS time_ok,
       ((q.excluded_query IS NULL OR NOT i.search_vector @@ q.excluded_query)
        AND i.region=q.region AND i.severity>=q.min_severity AND i.occurred_at>=q.since_utc) AS final_match,
       ts_rank_cd(ARRAY[0.1,0.2,0.4,1.0],i.search_vector,q.phrase_query && q.concept_query,32) AS text_rank,
       ts_headline('english',i.title || '. ' || i.body,q.phrase_query && q.concept_query,
                   'StartSel=<hit>,StopSel=</hit>,MaxFragments=2,MaxWords=24,MinWords=8') AS headline
FROM request_queries q
JOIN incidents i ON i.search_vector @@ q.phrase_query AND i.search_vector @@ q.concept_query;

CREATE VIEW search_queue AS
WITH ranked AS (
    SELECT r.*,
           round((r.text_rank*1000+r.severity)::numeric,6) AS priority_score,
           row_number() OVER(PARTITION BY r.request_id ORDER BY r.text_rank DESC,r.severity DESC,r.occurred_at DESC,r.incident_id) AS queue_order
    FROM search_review r
    WHERE r.final_match
)
SELECT k.*
FROM ranked k
JOIN search_requests q USING(request_id)
WHERE k.queue_order<=q.result_limit;
