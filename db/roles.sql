-- Once per dedicated Meko AMP deployment. Give each login exactly one role outside this script.
CREATE ROLE analyst_ro NOLOGIN;
CREATE ROLE guard_ro NOLOGIN;
CREATE ROLE hydrator_ro NOLOGIN;
CREATE ROLE measurement_ro NOLOGIN;
CREATE ROLE app_rw NOLOGIN;
