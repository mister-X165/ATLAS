"""Resolve geographic mentions against an offline GeoNames index."""
import json,re,sqlite3,unicodedata
from pathlib import Path
from functools import lru_cache

DB=Path(__file__).resolve().parent.parent/"data"/"geonames-cities.sqlite"
STOP={"more","said","news","this","that","with","from","after","before","today","world","report",
      "about","will","their","president","government","minister","company","market","video","live",
      "новости","сегодня","россия","россии","украина","украины","москва","moscow"}
# "Москва" and "Moscow" are restored below because they are frequently actual place mentions.
STOP-= {"москва","moscow"}
COUNTRY_ALIASES={
 "Russia":["россия","россии","россию","рф"],
 "United States":["сша","соединенные штаты","соединенных штатов","united states","usa"],
 "United Kingdom":["великобритания","великобритании","британия","британии","united kingdom","britain","uk"],
 "Ukraine":["украина","украине","украины","ukraine"],
 "France":["франция","франции","france"],
 "Germany":["германия","германии","germany"],
 "China":["китай","китае","китая","china"],
 "Turkey":["турция","турции","turkey","türkiye"],
 "India":["индия","индии","india"],
 "Georgia":["грузия","грузии"],
}
COUNTRY_LABELS={"Russia":"Россия","United States":"США","United Kingdom":"Великобритания",
                "Ukraine":"Украина","France":"Франция","Germany":"Германия","China":"Китай",
                "Turkey":"Турция","India":"Индия","Georgia":"Грузия"}
PERSON_GIVEN = {"владимир","владимира","александр","александра","михаил","михаила",
                "николай","николая","иван","ивана","мария","марии","георгий","георгия"}

def normalize(text):
    return re.sub(r"[^\w]+"," ",unicodedata.normalize("NFKC",text).casefold().replace("ё","е"),flags=re.UNICODE).strip()

def tokens(text):
    return re.findall(r"[^\W_]+",normalize(text),re.UNICODE)

def word_tokens(text):
    words=re.findall(r"[^\W_]+",unicodedata.normalize("NFKC",text),re.UNICODE)
    return [normalize(word) for word in words], [bool(word and word[0].isupper()) for word in words]

def contains(text,phrase):
    return bool(phrase and re.search(r"(?<!\w)"+re.escape(phrase)+r"(?!\w)",text))

def candidates_for(texts, path=DB):
    phrases=set()
    for text in texts:
        words,capitalized=word_tokens(text)
        for i in range(len(words)):
            if not capitalized[i]:continue
            for size in range(1,min(4,len(words)-i)+1):
                phrase=" ".join(words[i:i+size])
                if len(phrase)>=4 and phrase not in STOP:
                    phrases.add(phrase)
    if not path.is_file():return {}
    out={}
    with sqlite3.connect("file:"+str(path.resolve()).replace("\\","/")+"?mode=ro",uri=True) as db:
        values=list(phrases)
        for index in range(0,len(values),400):
            chunk=values[index:index+400]
            if not chunk:continue
            sql="select a.name,p.id,a.display,p.country,p.region,p.lat,p.lon,p.pop from aliases a join places p on a.id=p.id where a.name in ("+",".join("?" for _ in chunk)+")"
            for alias,ident,name,country,region,lat,lon,pop in db.execute(sql,chunk):
                out.setdefault(alias,[]).append(dict(id=ident,name=name,country=country,region=region,lat=lat,lon=lon,pop=pop))
    return out

def resolve(text,index):
    words,capitalized=word_tokens(text)
    context=" ".join(words)
    spans=[]
    for position in range(len(words)):
        if not capitalized[position]:continue
        for size in range(min(4,len(words)-position),0,-1):
            mention=" ".join(words[position:position+size])
            if mention in STOP or mention not in index:continue
            if size == 1 and mention in PERSON_GIVEN and position + 1 < len(words) and capitalized[position + 1]:
                continue
            if any(position < end and position+size > start for start,end in spans):continue
            yield mention,index[mention],context
            spans.append((position,position+size))
            break

def select(mention, options, context):
    matched=[]
    for item in options:
        names=[normalize(item["country"]),normalize(item["region"])]
        names += [normalize(n) for n in COUNTRY_ALIASES.get(item["country"],[])]
        if any(n!=mention and len(n)>2 and contains(context,n) for n in names):
            matched.append(item)
    pool=matched or options
    ranked=sorted(pool,key=lambda p:(p["pop"],-p["id"]),reverse=True)
    if not ranked:return None,[]
    if len(ranked)==1:
        choice,method=ranked[0],("контекст страны или региона" if matched else "единственное совпадение")
    elif matched and ranked[0]["country"]!=ranked[1]["country"] and ranked[0]["pop"]>=20*max(ranked[1]["pop"],1):
        choice,method=ranked[0],"контекст и население"
    elif not matched and ranked[0]["pop"]>=500000 and ranked[0]["pop"]>=20*max(ranked[1]["pop"],1):
        choice,method=ranked[0],"крупнейший населённый пункт"
    else:return None,ranked[:4]
    selected={k:choice[k] for k in ("id","name","country","region","lat","lon")}
    selected.update(mention=mention,method=method,precision="центр населённого пункта",
                    url="https://www.geonames.org/"+str(choice["id"]))
    return selected,[]

@lru_cache(maxsize=1)
def country_capitals():
    source=Path(__file__).resolve().parent.parent/"web_ar_ui"/"cities.json"
    try:
        rows=json.loads(source.read_text(encoding="utf8"))
    except (OSError,ValueError):
        return {}
    result={}
    for country in COUNTRY_ALIASES:
        alternate="United States of America" if country=="United States" else country
        place=next((p for p in rows if p.get("capital") and p.get("country")==alternate),None)
        if place:result[country]=place
    return result

def annotate(items):
    news=[i for i in items if i.get("source")!="USGS"]
    texts=[i.get("title","")+" "+i.get("description","") for i in news]
    index=candidates_for(texts)
    for item,text in zip(news,texts):
        selected=[]
        ambiguous=[]
        seen=set()
        for alias,options,context in resolve(text,index):
            location,alternatives=select(alias,options,context)
            if location and location["id"] not in seen:
                seen.add(location["id"]);selected.append(location)
            elif alternatives:
                ambiguous.append(dict(mention=alias,choices=[{k:x[k] for k in ("name","country","region","lat","lon")} for x in alternatives]))
        context=normalize(text)
        for country,place in country_capitals().items():
            if any(location["country"]==country for location in selected):continue
            aliases=COUNTRY_ALIASES[country] if country == "Georgia" else [country,*COUNTRY_ALIASES[country]]
            mention=next((term for term in aliases if contains(context,normalize(term))),None)
            if mention:
                selected.append(dict(id="country-"+country,name=COUNTRY_LABELS[country],
                    country=country,region="",lat=place["lat"],lon=place["lon"],mention=mention,
                    method="упоминание страны; ориентир в столице",
                    precision="страна, положение события неизвестно",
                    url="https://www.naturalearthdata.com/"))
        item["locations"]=selected[:5]
        item["ambiguous_locations"]=ambiguous[:5]
    return items
