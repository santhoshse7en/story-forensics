-- P1 pool flags (02). Run from the story-forensics repo root:
--   sqlite3 <scratch>/work.db < pipelines/corpus/p1/pool_flags.sql
-- The source DB is attached with mode=ro; all derived tables go to the scratch work.db, never to cinematic-universe.
ATTACH 'file:../cinematic-universe/data/tmdb/cinematic.sqlite?mode=ro' AS src;
.timer on
CREATE TABLE f AS
SELECT m.tmdb_id, lower(m.title) lt, substr(m.release_date,1,4) yr, m.original_language lang,
  coalesce(m.adult,0) adult, m.video, m.runtime, coalesce(m.vote_count,0) vc, m.imdb_id,
  trim(m.overview,' '||char(9,10,13,160)) ov, m.title
FROM src.movies m;
CREATE INDEX f_id ON f(tmdb_id);
CREATE TABLE g AS SELECT tmdb_id,
  max(genre_id=99) doc, count(*) ngen,
  sum(genre_id NOT IN (10402,10770,35,28)) nstory  -- genres other than Music, TV Movie, Comedy, Action
  FROM src.movie_genres GROUP BY tmdb_id;
CREATE INDEX g_id ON g(tmdb_id);
-- keyword cues for non-narrative content
CREATE TABLE kwc AS SELECT DISTINCT tmdb_id FROM src.movie_keywords WHERE keyword_id IN
 (6029,156205,318730,304615,162066,342125,258963,217042,247857,253350,209848,  -- concerts
  11634,                                                                        -- live performance
  9716,276162,                                                                  -- stand-up
  5970,206441,339315,331674,368912,228669,360477,317161,310731,362122,206567,   -- wrestling events
  9817,50244,                                                                   -- behind the scenes, making of
  5699,12197,190200,363314,                                                     -- music video, compilations
  163412,209882,155861);                                                        -- fitness, workout
CREATE INDEX kwc_id ON kwc(tmdb_id);
CREATE TABLE bp AS SELECT ov, count(*) n FROM f WHERE length(ov)>=40 GROUP BY ov HAVING count(*)>=3;
CREATE INDEX bp_ov ON bp(ov);
CREATE TABLE dirs AS SELECT DISTINCT tmdb_id, person_id FROM src.crew WHERE job='Director';
CREATE INDEX dirs_i ON dirs(tmdb_id, person_id);
-- same lower(title) + known year, linked by shared director or identical overview (>=40)
CREATE TABLE grp AS SELECT lt, yr FROM f WHERE yr IS NOT NULL AND yr<>'' GROUP BY lt, yr HAVING count(*)>1;
CREATE TABLE gm AS SELECT f.* , (f.imdb_id IS NOT NULL AND f.imdb_id<>'') hasimdb FROM f JOIN grp USING(lt,yr);
CREATE INDEX gm_k ON gm(lt,yr);
CREATE TABLE dup AS SELECT DISTINCT b.tmdb_id, a.tmdb_id canon FROM gm a JOIN gm b ON a.lt=b.lt AND a.yr=b.yr AND a.tmdb_id<>b.tmdb_id
 WHERE ( (length(a.ov)>=40 AND a.ov=b.ov) OR EXISTS (SELECT 1 FROM dirs da JOIN dirs db ON da.person_id=db.person_id WHERE da.tmdb_id=a.tmdb_id AND db.tmdb_id=b.tmdb_id) )
 AND (a.hasimdb, a.vc, a.runtime>0, -a.tmdb_id) > (b.hasimdb, b.vc, b.runtime>0, -b.tmdb_id);
CREATE INDEX dup_id ON dup(tmdb_id);
CREATE TABLE fl AS SELECT f.tmdb_id, f.lang, f.vc, length(f.ov) olen, f.title, f.ov,
  f.adult=1 r_adult,
  coalesce(f.video,0)=1 r_video,
  coalesce(g.doc,0)=1 r_doc,
  f.runtime=0 r_runtime_missing,
  f.runtime BETWEEN 1 AND 40 r_runtime_short,
  coalesce(length(f.ov),0)<150 r_overview_short,
  f.ov IN (SELECT ov FROM bp) r_boilerplate,
  f.tmdb_id IN (SELECT tmdb_id FROM dup) r_duplicate,
  ( coalesce(g.nstory,0)=0 AND (
      f.tmdb_id IN (SELECT tmdb_id FROM kwc)
      OR lower(f.title) LIKE '%live at %' OR lower(f.title) LIKE '%live in %' OR lower(f.title) LIKE '%in concert%'
      OR lower(f.title) LIKE '%concert%' OR lower(f.title) LIKE '% tour%' OR lower(f.title) LIKE '%wwe %'
      OR lower(f.title) LIKE '%wrestlemania%' OR lower(f.title) LIKE '%making of%' OR lower(f.title) LIKE '%workout%'
      OR lower(f.ov) LIKE '%live concert%' OR lower(f.ov) LIKE '%concert film%' OR lower(f.ov) LIKE '%recorded live%'
      OR lower(f.ov) LIKE '%stand-up special%' OR lower(f.ov) LIKE '%comedy special%' OR lower(f.ov) LIKE '%pay-per-view%'
      OR lower(f.ov) LIKE '%wrestling event%' OR lower(f.ov) LIKE '%behind the scenes%' OR lower(f.ov) LIKE '%workout%'
      OR lower(f.ov) LIKE '%setlist%' OR lower(f.ov) LIKE '%set list%' OR lower(f.ov) LIKE '%track list%' OR lower(f.ov) LIKE '%tracklist%'
  )) r_nonnarr
FROM f LEFT JOIN g USING(tmdb_id);

DROP TABLE IF EXISTS fr;
CREATE TABLE fr AS SELECT *, CASE
 WHEN r_adult THEN '1_adult' WHEN r_video THEN '2_video' WHEN r_doc THEN '3_documentary'
 WHEN r_runtime_missing THEN '4_runtime_missing' WHEN r_runtime_short THEN '5_runtime_le_40'
 WHEN r_overview_short THEN '6_overview_lt_150' WHEN r_boilerplate THEN '7_boilerplate'
 WHEN r_duplicate THEN '8_duplicate' WHEN r_nonnarr THEN '9_non_narrative_suspect' ELSE 'in_pool' END primary_reason
FROM fl;
