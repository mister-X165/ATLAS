"""Build the offline gazetteer from GeoNames dumps already downloaded by the user."""
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path
from zipfile import ZipFile

def normalize(value):
    value=unicodedata.normalize("NFKC",value).casefold().replace("ё","е")
    return re.sub(r"[^\w]+"," ",value,flags=re.UNICODE).strip()

def variants(s):
    yield s
    if not re.fullmatch("[а-я]+",s) or len(s)<4:return
    if s.endswith("а"):ends=("е","ы","у","ой")
    elif s.endswith("я"):ends=("е","и","ю","ей")
    elif s.endswith("й"):ends=("я","е","ю","ем")
    elif s.endswith("ь"):ends=("и","ю","ью")
    elif s[-1] in "бвгджзклмнпрстфхцчшщ":ends=("а","е","у","ом");s=s+" "
    else:return
    for end in ends:yield s[:-1]+end

def build(work,output):
    regions={}
    for line in (work/"admin1CodesASCII.txt").read_text("utf8").splitlines():
        parts=line.split("\t")
        if len(parts)>1:regions[parts[0]]=parts[1]
    countries={}
    for line in (work/"countryInfo.txt").read_text("utf8").splitlines():
        if line.startswith("#"):continue
        parts=line.split("\t")
        if len(parts)>4:countries[parts[0]]=parts[4]
    with sqlite3.connect(output) as db:
        db.executescript("create table places(id integer primary key,name text,country text,region text,lat real,lon real,pop integer);create table aliases(name text,id integer,display text,primary key(name,id)) without rowid;")
        with ZipFile(work/"cities15000.zip").open("cities15000.txt") as source:
            for line in source:
                parts=line.decode("utf8").rstrip("\n").split("\t")
                if len(parts)<19:continue
                ident=int(parts[0]);name=parts[1]
                alternatives=[x for x in parts[3].split(",") if re.search("[А-Яа-яЁё]",x)]
                country=countries.get(parts[8],parts[8])
                region=regions.get(parts[8]+"."+parts[10],"")
                db.execute("insert into places values(?,?,?,?,?,?,?)",(ident,name,country,region,float(parts[4]),float(parts[5]),int(parts[14] or "0")))
                for original in [name,parts[2]]+alternatives[:12]:
                    value=normalize(original)
                    if not 4<=len(value)<=60 or len(value.split())>4:continue
                    for alias in variants(value):
                        if len(alias)>=4:db.execute("insert or ignore into aliases values(?,?,?)",(alias,ident,original))
if __name__=="__main__":
    if len(sys.argv)!=3:raise SystemExit("python build_index.py путь_к_дампам новый.sqlite")
    target=Path(sys.argv[2])
    if target.exists():raise SystemExit("Файл назначения уже существует")
    build(Path(sys.argv[1]),target)
