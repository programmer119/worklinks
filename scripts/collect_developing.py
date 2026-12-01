#!/usr/bin/env python3
"""Isolated development-country procurement collection; no domestic/UK/EU/Canada writes."""
import argparse, datetime as dt, json, pathlib, re, time, hashlib, os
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
# Only official, authorized machine interfaces. No browser execution or challenge bypass.
# UNGM's documented OData endpoint requires an authorized user access token.
# https://developer.ungm.org/Article/GetNotices
# https://developer.ungm.org/Article/SearchNotices
UNGM_API="https://www.ungm.org/API/Notices"
SOURCE_METHODS={"wb":"official_api","idlo":"official_http_table","ungm":"authorized_api"}
def ungm(allowed,names,days):
    token=os.environ.get("UNGM_ACCESS_TOKEN","").strip()
    if not token:
        raise ValueError("Official UNGM API requires authorized user access token; no public bulk API access verified")
    from bs4 import BeautifulSoup
    from urllib.error import HTTPError
    cutoff=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    url=UNGM_API+"?"+urlencode({"$filter":"Status eq 'Finalized' and DatePublished ge "+cutoff,"$orderby":"DatePublished desc"})
    out={};seen=set();scanned=0
    for page in range(200):
        parts=urlsplit(url)
        if parts.scheme!="https" or parts.netloc!="www.ungm.org" or parts.path.lower()!="/api/notices":
            raise ValueError("Unexpected UNGM pagination URL")
        if url in seen:raise ValueError("UNGM API pagination repeated")
        seen.add(url)
        req=Request(url,headers={"Authorization":"Bearer "+token,"Accept":"application/json","User-Agent":"WorkLinks procurement collector (contact@suaveforge.com)"})
        # Do not forward authorization credentials to redirect destinations.
        from urllib.request import build_opener, HTTPRedirectHandler
        class NoRedirect(HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs):return None
        try:
            with build_opener(NoRedirect()).open(req,timeout=30) as resp:d=json.load(resp)
        except HTTPError as e:raise ValueError("UNGM authorized API HTTP "+str(e.code)) from None
        rows=d.get("value")
        if not isinstance(rows,list):raise ValueError("UNGM OData schema not recognized")
        scanned+=len(rows)
        for x in rows:
            if not isinstance(x,dict) or x.get("Status")!="Finalized":continue
            ident=scalar(x.get("Id"));title=scalar(x.get("Title"))
            if not ident.isdigit():continue
            body=BeautifulSoup(scalar(x.get("Description")),"html.parser").get_text(" ",strip=True)
            if not WORDS.search(title+" "+body):continue
            codes=sorted(set(x.get("CountryISO3Codes") or [])&allowed)
            r=make("ungm",ident,title,codes,"https://www.ungm.org/Public/Notice/"+ident,buyer="",published=scalar(x.get("DatePublished")),deadline=scalar(x.get("Deadline")),stage=scalar(x.get("Type")),reference=scalar(x.get("Reference")),description=body[:12000],scope="authorized official API; accessible agency scope")
            if r:out[ident]=r
        nxt=d.get("@odata.nextLink")
        if not nxt:break
        url=urljoin(UNGM_API,nxt)
        time.sleep(.5)
    else:raise ValueError("UNGM API pagination cap reached")
    if not scanned:raise ValueError("UNGM API returned no notices; authorized scope not verified")
    return list(out.values()),"partial: authorized API coverage depends on granted agency scope",scanned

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
                if state=="ok":saved[k]={}
                saved[k].update({r["id"]:r for r in rows})
                status[k]={"state":state,"method":SOURCE_METHODS[k],"checked":now(),"count":len(saved[k]),"scanned":scanned,"freshIds":[r["id"] for r in rows],"lastSuccess":now() if state=="ok" else old.get("sources",{}).get(k,{}).get("lastSuccess")}
                print(k,state,scanned,len(rows),flush=True)
            except Exception as e:
                status[k]={"state":"error","method":SOURCE_METHODS.get(k,"api_not_verified"),"checked":now(),"count":len(saved[k]),"freshIds":[],"lastSuccess":old.get("sources",{}).get(k,{}).get("lastSuccess"),"error":str(e)[:600]}
                print(k,"ERROR",str(e),flush=True)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    temp=a.output.with_suffix(".tmp")
    temp.write_text(json.dumps({"generatedAt":now(),"sources":status,"notices":[r for rows in saved.values() for r in rows.values()]},ensure_ascii=False),encoding="utf8")
    temp.replace(a.output)
if __name__=="__main__":main()
