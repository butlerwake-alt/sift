"""Build the frozen FOMC decision list for FED-PREREG from federalreserve.gov sources.

Sources (downloaded 2026-12-07):
- https://www.federalreserve.gov/monetarypolicy/fomchistorical<YEAR>.htm (2013-2020)
- https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm (2021-2026)
- Each meeting's statement: https://www.federalreserve.gov/newsevents/pressreleases/monetary<YYYYMMDD>a.htm
- Target-range change table: https://www.federalreserve.gov/monetarypolicy/openmarket.htm
Decision day D = the date in the statement's URL = the day the statement was released (2:00 p.m. ET for
scheduled meetings)."""
import csv

# (decision_date, decision, change_bp, target_range_after, scheduled, note)
M = [
("2013-01-30","hold",0,"0-0.25",True,""),
("2013-03-20","hold",0,"0-0.25",True,""),
("2013-05-01","hold",0,"0-0.25",True,""),
("2013-06-19","hold",0,"0-0.25",True,""),
("2013-07-31","hold",0,"0-0.25",True,""),
("2013-09-18","hold",0,"0-0.25",True,""),
("2013-10-30","hold",0,"0-0.25",True,""),
("2013-12-18","hold",0,"0-0.25",True,""),
("2014-01-29","hold",0,"0-0.25",True,""),
("2014-03-19","hold",0,"0-0.25",True,""),
("2014-04-30","hold",0,"0-0.25",True,""),
("2014-06-18","hold",0,"0-0.25",True,""),
("2014-07-30","hold",0,"0-0.25",True,""),
("2014-09-17","hold",0,"0-0.25",True,""),
("2014-10-29","hold",0,"0-0.25",True,""),
("2014-12-17","hold",0,"0-0.25",True,""),
("2015-01-28","hold",0,"0-0.25",True,""),
("2015-03-18","hold",0,"0-0.25",True,""),
("2015-04-29","hold",0,"0-0.25",True,""),
("2015-06-17","hold",0,"0-0.25",True,""),
("2015-07-29","hold",0,"0-0.25",True,""),
("2015-09-17","hold",0,"0-0.25",True,"Thursday statement"),
("2015-10-28","hold",0,"0-0.25",True,""),
("2015-12-16","hike",25,"0.25-0.50",True,""),
("2016-01-27","hold",0,"0.25-0.50",True,""),
("2016-03-16","hold",0,"0.25-0.50",True,""),
("2016-04-27","hold",0,"0.25-0.50",True,""),
("2016-06-15","hold",0,"0.25-0.50",True,""),
("2016-07-27","hold",0,"0.25-0.50",True,""),
("2016-09-21","hold",0,"0.25-0.50",True,""),
("2016-11-02","hold",0,"0.25-0.50",True,""),
("2016-12-14","hike",25,"0.50-0.75",True,""),
("2017-02-01","hold",0,"0.50-0.75",True,""),
("2017-03-15","hike",25,"0.75-1.00",True,""),
("2017-05-03","hold",0,"0.75-1.00",True,""),
("2017-06-14","hike",25,"1.00-1.25",True,""),
("2017-07-26","hold",0,"1.00-1.25",True,""),
("2017-09-20","hold",0,"1.00-1.25",True,""),
("2017-11-01","hold",0,"1.00-1.25",True,""),
("2017-12-13","hike",25,"1.25-1.50",True,""),
("2018-01-31","hold",0,"1.25-1.50",True,""),
("2018-03-21","hike",25,"1.50-1.75",True,""),
("2018-05-02","hold",0,"1.50-1.75",True,""),
("2018-06-13","hike",25,"1.75-2.00",True,""),
("2018-08-01","hold",0,"1.75-2.00",True,""),
("2018-09-26","hike",25,"2.00-2.25",True,""),
("2018-11-08","hold",0,"2.00-2.25",True,"Thursday statement"),
("2018-12-19","hike",25,"2.25-2.50",True,""),
("2019-01-30","hold",0,"2.25-2.50",True,""),
("2019-03-20","hold",0,"2.25-2.50",True,""),
("2019-05-01","hold",0,"2.25-2.50",True,""),
("2019-06-19","hold",0,"2.25-2.50",True,""),
("2019-07-31","cut",-25,"2.00-2.25",True,""),
("2019-09-18","cut",-25,"1.75-2.00",True,""),
("2019-10-30","cut",-25,"1.50-1.75",True,""),
("2019-12-11","hold",0,"1.50-1.75",True,""),
("2020-01-29","hold",0,"1.50-1.75",True,""),
("2020-03-03","cut",-50,"1.00-1.25",False,"UNSCHEDULED emergency meeting (held Mar 2); statement 10:00 a.m. ET"),
("2020-03-15","cut",-100,"0-0.25",False,"UNSCHEDULED emergency meeting, Sunday; statement 5:00 p.m. EDT"),
("2020-04-29","hold",0,"0-0.25",True,""),
("2020-06-10","hold",0,"0-0.25",True,""),
("2020-07-29","hold",0,"0-0.25",True,""),
("2020-09-16","hold",0,"0-0.25",True,""),
("2020-11-05","hold",0,"0-0.25",True,"Thursday statement"),
("2020-12-16","hold",0,"0-0.25",True,""),
("2021-01-27","hold",0,"0-0.25",True,""),
("2021-03-17","hold",0,"0-0.25",True,""),
("2021-04-28","hold",0,"0-0.25",True,""),
("2021-06-16","hold",0,"0-0.25",True,""),
("2021-07-28","hold",0,"0-0.25",True,""),
("2021-09-22","hold",0,"0-0.25",True,""),
("2021-11-03","hold",0,"0-0.25",True,""),
("2021-12-15","hold",0,"0-0.25",True,""),
("2022-01-26","hold",0,"0-0.25",True,""),
("2022-03-16","hike",25,"0.25-0.50",True,""),
("2022-05-04","hike",50,"0.75-1.00",True,""),
("2022-06-15","hike",75,"1.50-1.75",True,""),
("2022-07-27","hike",75,"2.25-2.50",True,""),
("2022-09-21","hike",75,"3.00-3.25",True,""),
("2022-11-02","hike",75,"3.75-4.00",True,""),
("2022-12-14","hike",50,"4.25-4.50",True,""),
("2023-02-01","hike",25,"4.50-4.75",True,""),
("2023-03-22","hike",25,"4.75-5.00",True,""),
("2023-05-03","hike",25,"5.00-5.25",True,""),
("2023-06-14","hold",0,"5.00-5.25",True,""),
("2023-07-26","hike",25,"5.25-5.50",True,""),
("2023-09-20","hold",0,"5.25-5.50",True,""),
("2023-11-01","hold",0,"5.25-5.50",True,""),
("2023-12-13","hold",0,"5.25-5.50",True,""),
("2024-01-31","hold",0,"5.25-5.50",True,""),
("2024-03-20","hold",0,"5.25-5.50",True,""),
("2024-05-01","hold",0,"5.25-5.50",True,""),
("2024-06-12","hold",0,"5.25-5.50",True,""),
("2024-07-31","hold",0,"5.25-5.50",True,""),
("2024-09-18","cut",-50,"4.75-5.00",True,""),
("2024-11-07","cut",-25,"4.50-4.75",True,"Thursday statement"),
("2024-12-18","cut",-25,"4.25-4.50",True,""),
("2025-01-29","hold",0,"4.25-4.50",True,""),
("2025-03-19","hold",0,"4.25-4.50",True,""),
("2025-05-07","hold",0,"4.25-4.50",True,""),
("2025-06-18","hold",0,"4.25-4.50",True,""),
("2025-07-30","hold",0,"4.25-4.50",True,""),
("2025-09-17","cut",-25,"4.00-4.25",True,""),
("2025-10-29","cut",-25,"3.75-4.00",True,""),
("2025-12-10","cut",-25,"3.50-3.75",True,""),
("2026-01-28","hold",0,"3.50-3.75",True,""),
("2026-03-18","hold",0,"3.50-3.75",True,""),
("2026-04-29","hold",0,"3.50-3.75",True,""),
("2026-06-17","hold",0,"3.50-3.75",True,""),
("2026-07-29","hold",0,"3.50-3.75",True,""),
("2026-09-16","hike",25,"3.75-4.00",True,""),
("2026-10-28","hold",0,"3.75-4.00",True,""),
]
import datetime as dt
with open("fomc_decisions.csv","w",newline="") as f:
    w=csv.writer(f)
    w.writerow(["decision_date","weekday","decision","change_bp","target_range_after_pct","scheduled","split","note","statement_url"])
    for d,dec,bp,rng,sch,note in M:
        x=dt.date.fromisoformat(d)
        split="holdout" if x>=dt.date(2023,12,7) else "in_sample"
        url=f"https://www.federalreserve.gov/newsevents/pressreleases/monetary{d.replace('-','')}a.htm"
        w.writerow([d,x.strftime("%a"),dec,bp,rng,"scheduled" if sch else "unscheduled",split,note,url])
from collections import Counter
print(len(M), Counter(m[1] for m in M))
print("holdout", sum(dt.date.fromisoformat(m[0])>=dt.date(2023,12,7) for m in M))
print("holdout by type", Counter(m[1] for m in M if dt.date.fromisoformat(m[0])>=dt.date(2023,12,7)))
