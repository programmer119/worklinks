#!/usr/bin/env python3
"""Isolated development-country procurement collection; no domestic/UK/EU/Canada writes."""
import argparse, datetime as dt, json, pathlib, re, time, hashlib
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import Request, urlopen
import pycountry

SOURCES={
"wb":"https://search.worldbank.org/api/v2/procnotices",
"idlo":"https://www.idlo.int/procurements-and-tenders/opportunities",
"ungm":"https://www.ungm.org/Public/Notice",
"adb":"https://www.adb.org/business/project-procurement/business-opportunities",
"afdb":"https://www.afdb.org/en/documents/project-related-procurement/procurement-notices/specific-procurement-notices",
"ebrd":"https://ecepp.ebrd.com/",
"idb":"https://www.iadb.org/en/how-we-can-work-together/procurement/procurement-projects/procurement-notices",
"aiib":"https://www.aiib.org/en/opportunities/business/project-procurement/list.html",
"edcf":"https://www.edcfkorea.go.kr/fe/HPHFFE066M01"}
TERMS=["software","information system","digital platform","application development","case management","management information","web development","digitalization","information technology","cybersecurity","data platform","IT services","système d'information","logiciel","sistema de información","정보시스템","소프트웨어"]
WORDS=re.compile(r"software|information systems?|digital (?:platform|system|transformation|i[sz]ation)|application development|case management|management information|web development|information technology|cybersecurity|data platform|IT services|système d.information|logiciel|sistema de información|sistema informático|정보시스템|소프트웨어|전산|시스템 구축",re.I)
EXCLUDE=set("KOR GBR CAN USA AUS NZL JPN AUT BEL BGR HRV CYP CZE DNK EST FIN FRA DEU GRC HUN IRL ITA LVA LTU LUX MLT NLD POL PRT ROU SVK SVN ESP SWE CHE NOR ISL LIE".split())
ALIASES={"Moldova":"MDA","Republic of Moldova":"MDA","Moldova, Republic of":"MDA","Viet Nam":"VNM","Vietnam":"VNM","Kyrgyz Republic":"KGZ","Laos":"LAO","Lao PDR":"LAO","Côte d'Ivoire":"CIV","Cote d'Ivoire":"CIV","Tanzania":"TZA","Bolivia":"BOL","Venezuela":"VEN","Palestine":"PSE","West Bank and Gaza":"PSE","Türkiye":"TUR","Turkey":"TUR","Kosovo":"XKX","Democratic Republic of the Congo":"COD","Republic of the Congo":"COG","Syria":"SYR","Iran":"IRN","South Korea":"KOR","United Kingdom":"GBR","United States":"USA"}
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def get(url):
    with urlopen(Request(url,headers={"User-Agent":"WorkLinks development procurement collector (contact@suaveforge.com)","Accept":"application/json"}),timeout=45) as r:return json.load(r)
def countries():
    d=get("https://api.worldbank.org/v2/country?format=json&per_page=400")
    rows=d[1]; allowed={r["id"] for r in rows if r.get("region",{}).get("id")!="NA" and r.get("incomeLevel",{}).get("id") in ("LIC","LMC","UMC")}-EXCLUDE
    if len(allowed)<100:raise ValueError("World Bank country classification incomplete")
    names={r["name"]:r["id"] for r in rows if r["id"] in allowed}
    for c in pycountry.countries:
        if c.alpha_3 in allowed:
            names[c.name]=c.alpha_3
            if hasattr(c,"official_name"):names[c.official_name]=c.alpha_3
    names.update({k:v for k,v in ALIASES.items() if v in allowed})
    return allowed,names
def country_codes(text,names):
    # Match longest known name first; avoid matching Niger inside Nigeria.
    return sorted({code for name,code in names.items() if re.search(r"(?<![\w])"+re.escape(name)+r"(?![\w])",text,re.I)})
def scalar(x):
    if isinstance(x,list):return " | ".join(map(scalar,x))
    if isinstance(x,dict):return " | ".join(map(scalar,x.values()))
    return str(x or "")
def make(source,id,title,codes,url,**fields):
    if not id or not title or not codes or urlsplit(url).scheme!="https":return None
    return dict(source=source,id=id,title=title,countries=codes,url=url,**fields)
def wb(allowed,names,days):
    start=(dt.date.today()-dt.timedelta(days=days)).isoformat()
    out={};count=0;offset=0
    while True:
        d=get(SOURCES["wb"]+"?"+urlencode({"format":"json","rows":100,"os":offset,"submission_strdate":start,"apilang":"en"}))
        raw=d.get("procnotices")
        if not isinstance(raw,(dict,list)):raise ValueError("WB API schema not recognized")
        batch=list(raw.values()) if isinstance(raw,dict) else raw
        if not batch:break
        count+=len(batch)
        for x in batch:
            if not isinstance(x,dict):continue
            title=scalar(x.get("bid_description") or x.get("title") or x.get("notice_title") or x.get("project_name"))
            body=scalar(x.get("notice_text") or x.get("description"))
            if not WORDS.search(title+" "+body):continue
            codes=country_codes(scalar(x.get("project_ctry_name") or x.get("countryname") or x.get("country_name")),names)
            for c in re.findall(r"\b[A-Z]{3}\b",scalar(x.get("project_ctry_code") or x.get("country_code"))):
                if c in allowed:codes.append(c)
            ident=scalar(x.get("id") or x.get("notice_id") or x.get("noticeid"))
            url=scalar(x.get("url") or x.get("notice_url"))
            if not url.startswith("https://"):url="https://projects.worldbank.org/en/projects-operations/procurement-detail/"+ident
            r=make("wb",ident,title,sorted(set(codes)),url,buyer=scalar(x.get("buyer_name") or x.get("contact_organization")),published=scalar(x.get("submission_date") or x.get("publication_date")),deadline=scalar(x.get("deadline_date") or x.get("deadline")),stage=scalar(x.get("notice_type") or x.get("notice_type_exact")),reference=scalar(x.get("bid_reference_no") or x.get("borrower_reference")),description=body[:12000])
            if r:out[ident]=r
        offset+=len(batch)
        total=d.get("total")
        if len(batch)<100 or (str(total).isdigit() and offset>=int(total)):break
        if offset>=10000:raise ValueError("WB page cap; collection incomplete")
        time.sleep(.25)
    if count==0:raise ValueError("WB returned no notices; verify date/filter")
    return list(out.values()),"ok",count
# Public UNGM search uses a normal anonymous session, not the restricted agency API.
# Regression evidence: public form GET, session token POST, distinct page 0/1 (46620775431).
SOURCE_METHODS={"wb":"official_api","idlo":"official_http_table","ungm":"public_http_search"}
def ungm_deadline(text):
    m=re.fullmatch(r"(\d{1,2}-[A-Za-z]{3}-\d{4}\s+\d{2}:\d{2})\s+\(GMT\s*([+-])(\d{1,2})\.(\d{2})\)",text)
    if not m:raise ValueError("UNGM deadline format changed")
    minutes=int(m.group(3))*60+int(m.group(4))
    if m.group(2)=="-":minutes=-minutes
    return dt.datetime.strptime(m.group(1),"%d-%b-%Y %H:%M").replace(tzinfo=dt.timezone(dt.timedelta(minutes=minutes))).isoformat()
def ungm_parse(raw,names):
    from bs4 import BeautifulSoup
    soup=BeautifulSoup(raw,"html.parser")
    parsed=[]
    for row in soup.select(".tableRow.dataRow[data-noticeid]"):
        ident=row["data-noticeid"]
        cells=row.select(':scope > .tableCell')
        if not ident.isdigit() or len(cells)!=8:raise ValueError("UNGM notice row structure changed")
        title=cells[1].select_one(".ungm-title")
        link=cells[1].select_one('a[href="/Public/Notice/'+ident+'"]')
        deadline=cells[2].select_one("span")
        if not title or not link or not deadline or "resultAgency" not in cells[4].get("class",[]) or cells[6].get("data-description")!="Reference":
            raise ValueError("UNGM required notice fields missing")
        title=title.get_text(" ",strip=True)
        country=cells[7].get_text(" ",strip=True)
        stage=cells[5].get_text(" ",strip=True)
        published=dt.datetime.strptime(cells[3].get_text(" ",strip=True),"%d-%b-%Y").date().isoformat()
        closing=ungm_deadline(deadline.get_text(" ",strip=True))
        parsed.append(dict(id=ident,title=title,countries=country_codes(country,names),countryLabel=country,url=urljoin(SOURCES["ungm"],link["href"]),buyer=cells[4].get_text(" ",strip=True),published=published,deadline=closing,stage=stage,reference=cells[6].get_text(" ",strip=True)))
    if len(parsed)!=len({r["id"] for r in parsed}):raise ValueError("UNGM duplicate rows")
    return parsed,soup
def ungm(allowed,names,days):
    from bs4 import BeautifulSoup
    from urllib.request import build_opener,HTTPCookieProcessor
    from urllib.error import HTTPError
    from http.cookiejar import CookieJar
    root=SOURCES["ungm"]
    ua="WorkLinks public procurement collector (contact@suaveforge.com)"
    session=build_opener(HTTPCookieProcessor(CookieJar()))
    headers={"User-Agent":ua,"Accept":"text/html"}
    with session.open(Request(root,headers=headers),timeout=30) as r:
        html=BeautifulSoup(r.read(),"html.parser")
    token=html.select_one('input[name="__RequestVerificationToken"][value]')
    if token is None:raise ValueError("UNGM public session verification form unavailable")
    headers.update({"Content-Type":"application/json","Origin":"https://www.ungm.org","Referer":root,"X-Requested-With":"XMLHttpRequest","RequestVerificationToken":token["value"]})
    today=dt.datetime.now(dt.timezone.utc).strftime("%d-%b-%Y")
    payload={"PageIndex":0,"PageSize":15,"Title":"","Description":"","Reference":"","PublishedFrom":"","PublishedTo":"","DeadlineFrom":today,"DeadlineTo":"","Countries":[],"Agencies":[],"UNSPSCs":[],"NoticeTypes":[],"SortField":"DatePublished","SortAscending":False,"isPicker":False,"NoticeTASStatus":[],"IsSustainable":False,"NoticeDisplayType":None,"NoticeSearchTotalLabelId":"noticeSearchTotal","TypeOfCompetitions":[]}
    def search(page,title="",description=""):
        payload.update(PageIndex=page,Title=title,Description=description)
        req=Request(root+"/Search",data=json.dumps(payload).encode(),headers=headers)
        try:
            with session.open(req,timeout=30) as r:raw=r.read()
        except HTTPError as e:raise ValueError("UNGM public search HTTP "+str(e.code)) from None
        return ungm_parse(raw,names)
    # Live control checks: valid public session, and actually distinct pages.
    control0,_=search(0);time.sleep(.5);control1,_=search(1)
    if not control0 or not control1 or {x["id"] for x in control0}&{x["id"] for x in control1}:
        raise ValueError("UNGM live pagination control failed")
    print("UNGM_PUBLIC_PAGINATION=PASS",len(control0),len(control1),flush=True)
    # Complete all pages for selected title terms, plus description-specific searches.
    # This is keyword coverage, not a claim of all UNGM notices.
    out={};scanned=0;queried=0
    terms=list(dict.fromkeys(TERMS+["digital","ICT","information technology","system development","electronic records","digitization","database","digital transformation","IT consulting"]))
    for field,term in [("title",x) for x in terms]+[("description",x) for x in ["software development","information system","digital platform","case management","application development","cybersecurity"]]:
        seen=set()
        for page in range(40):
            time.sleep(.5)
            rows,soup=search(page,title=term if field=="title" else "",description=term if field=="description" else "")
            if not rows:
                text=soup.get_text(" ",strip=True)
                if not re.search(r"no (?:procurement opportunit(?:y|ies)|notices?|results?|records?)|0\s+(?:results?|notices?)",text,re.I):
                    raise ValueError("UNGM unexpected empty search response: "+field+" "+term)
                break
            ids={r["id"] for r in rows}
            if seen&ids:raise ValueError("UNGM repeated pagination for "+term)
            seen.update(ids);scanned+=len(rows)
            for r in rows:
                if not r["countries"]:continue
                if dt.datetime.fromisoformat(r["deadline"])<dt.datetime.now(dt.timezone.utc):continue
                if not WORDS.search(r["title"]) and not re.search(r"\b(?:ICT|digitiz\w*|digitis\w*|database|digital records|electronic records|system development|IT consulting)\b",r["title"],re.I) and field!="description":continue
                r.update(source="ungm",description="Official UNGM public listing: "+r["title"]+" | "+r["countryLabel"]+" | "+r["reference"],scope="public HTTP keyword search; candidate, confirm scope in original notice")
                out[r["id"]]=r
            if len(rows)<15:break
        else:raise ValueError("UNGM page cap reached: "+term)
        queried+=1
        print("UNGM query",field,term,"unique",len(seen),flush=True)
    if not scanned:raise ValueError("UNGM no notices across keyword queries")
    print("UNGM_PUBLIC_HTTP=PASS","queries",queried,"scanned",scanned,"eligible",len(out),flush=True)
    return list(out.values()),"partial: verified public HTTP keyword coverage, not full UNGM corpus",scanned

def unsupported_api(source):
    raise ValueError("Current official notice API not verified for "+source+"; browser collection disabled; retained data not refreshed")

def idlo(allowed,names,days):
    """IDLO's own public procurement table, not UNGM. Collect every currently open row."""
    from bs4 import BeautifulSoup
    from zoneinfo import ZoneInfo
    out={};scanned=0;seen=set()
    root=SOURCES["idlo"]
    for pg in range(110):
        url=root+"?"+urlencode({"page":pg})
        req=Request(url,headers={"User-Agent":"WorkLinks public procurement collector (contact@suaveforge.com)","Accept":"text/html"})
        with urlopen(req,timeout=30) as resp:
            soup=BeautifulSoup(resp.read(),"html.parser")
        table=next((t for t in soup.find_all("table") if "Reference Nr." in t.get_text(" ",strip=True) and "Closing Date" in t.get_text(" ",strip=True)),None)
        if table is None:raise ValueError("IDLO procurement table not recognized")
        entries=[tr for tr in table.find_all("tr") if len(tr.find_all("td",recursive=False))>=4]
        if not entries:raise ValueError("IDLO table has no records")
        sig=tuple(tr.get_text(" ",strip=True) for tr in entries)
        if sig in seen:raise ValueError("IDLO pagination repeated")
        seen.add(sig);scanned+=len(entries)
        open_count=0
        for tr in entries:
            cells=tr.find_all("td",recursive=False)
            reference,country,title,deadline=[x.get_text(" ",strip=True) for x in cells[:4]]
            if not re.search(r"\bOpen\b",deadline,re.I):continue
            open_count+=1
            title=re.sub(r"\s*Read full description\s*$","",title,flags=re.I).strip()
            if not (WORDS.search(title) or re.search(r"digitiz|digitis|digital records|penetration testing",title,re.I)):continue
            # Country column is sometimes empty; use country prefix in official title.
            codes=country_codes(country or title.replace("_"," ").split(" - ")[0],names)
            if not codes:continue
            links=[urljoin(url,x["href"]) for x in cells[2].find_all("a",href=True)]
            link=next((v for v in links if "/procurements-and-tenders/opportunities/" in v),None)
            if not link:raise ValueError("IDLO notice link missing")
            if not reference:
                reference=hashlib.sha256(link.encode()).hexdigest()[:24]
            ident=reference.strip()
            closing=""
            m=re.search(r"(\d{1,2}-[A-Za-z]{3}-\d{4}\s+\d{1,2}:\d{2}\s+[AP]M)",deadline,re.I)
            if m:
                try:closing=dt.datetime.strptime(m.group(1),"%d-%b-%Y %I:%M %p").replace(tzinfo=ZoneInfo("Europe/Rome")).isoformat()
                except ValueError:pass
            r=make("idlo",ident,title,codes,link,buyer="IDLO",published="",deadline=closing,stage="Open tender",reference=reference,description=tr.get_text(" ",strip=True),scope="official IDLO public tender table; closing time per listing")
            if r:out[ident]=r
        print("IDLO page",pg+1,"rows",len(entries),"open",open_count,"SW",len(out),flush=True)
        # Official listing sorted by closing date descending; after all closed,
        # verify next page is also closed before stopping.
        if open_count==0 and pg>0:break
        if not soup.select_one("li.pager__item--next, a[rel=next]"):
            # Drupal installations may use plain numbered pagination.
            nextlink=soup.find("a",href=re.compile(r"(?:[?&])page="+str(pg+1)+r"(?:&|$)"))
            if not nextlink:break
        time.sleep(1)
    else:raise ValueError("IDLO pagination cap reached")
    if not scanned:raise ValueError("IDLO no public rows")
    return list(out.values()),"ok",scanned

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--output",type=pathlib.Path,required=True)
    ap.add_argument("--days",type=int,default=60)
    a=ap.parse_args()
    old=json.loads(a.output.read_text()) if a.output.exists() else {}
    saved={k:{r["id"]:r for r in old.get("notices",[]) if r["source"]==k} for k in SOURCES}
    status={}
    try:allowed,names=countries()
    except Exception as e:
        for k in SOURCES:status[k]={"state":"error","error":"Country classification: "+str(e),"checked":now(),"count":len(saved[k])}
    else:
        for k in SOURCES:
            try:
                fn={"wb":wb,"idlo":idlo,"ungm":ungm}.get(k)
                if fn is None:unsupported_api(k)
                rows,state,scanned=fn(allowed,names,a.days)
                if state=="ok" or (k=="ungm" and state.startswith("partial: verified public HTTP")):saved[k]={}
                saved[k].update({r["id"]:r for r in rows})
                status[k]={"state":state,"method":SOURCE_METHODS[k],"checked":now(),"count":len(saved[k]),"scanned":scanned,"freshIds":[r["id"] for r in rows],"lastSuccess":now() if state=="ok" or (k=="ungm" and state.startswith("partial: verified public HTTP")) else old.get("sources",{}).get(k,{}).get("lastSuccess")}
                print(k,state,scanned,len(rows),flush=True)
            except Exception as e:
                status[k]={"state":"error","method":SOURCE_METHODS.get(k,"api_not_verified"),"checked":now(),"count":len(saved[k]),"freshIds":[],"lastSuccess":old.get("sources",{}).get(k,{}).get("lastSuccess"),"error":str(e)[:600]}
                print(k,"ERROR",str(e),flush=True)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    temp=a.output.with_suffix(".tmp")
    temp.write_text(json.dumps({"generatedAt":now(),"sources":status,"notices":[r for rows in saved.values() for r in rows.values()]},ensure_ascii=False),encoding="utf8")
    temp.replace(a.output)
if __name__=="__main__":main()
