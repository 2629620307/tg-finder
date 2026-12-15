import os,json,re
from html.parser import HTMLParser
from urllib.parse import urlsplit
from urllib.request import build_opener,HTTPRedirectHandler,Request

# Curated source: Telegram's own channel FAQ.
BUILTIN_PAGES={
    'telegram':'https://telegram.org/faq_channels/',
    'shckl':'https://www.mfa.gov.sg/travelling-overseas/travel-advisories-notices-and-visa-information/malaysia/',
    'datagovsg':'https://guide.data.gov.sg/',
    'artsresourcehub':'https://www.nac.gov.sg/support/arts-resource-hub/about-arts-resource-hub',
}

def pages():
    return BUILTIN_PAGES | json.loads(os.getenv('TRUSTED_INSTITUTION_PAGES','{}'))

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.names=set()
    def handle_starttag(self,tag,attrs):
        if tag!='a': return
        href=dict(attrs).get('href') or ''
        m=re.fullmatch(r'https://t\.me/([A-Za-z0-9_]{5,32})/?',href)
        if m: self.names.add(m.group(1).lower())

def verification_result(username):
    # Configuration is controlled by deployment operator, never by channel metadata.
    try:
        url=pages().get(username.lower(),'')
        if not url: return 'not_configured'
        p=urlsplit(url)
        if p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (None,443): return 'invalid_source'
        if not re.fullmatch(r'[a-zA-Z0-9.-]+',p.hostname) or '.' not in p.hostname: return 'invalid_source'
        # Only explicitly operator-trusted public sites; no redirects.
        with build_opener(NoRedirect()).open(Request(url,headers={'User-Agent':'TGFinder/1.0'}),timeout=8) as response:
            if response.headers.get_content_type()!='text/html': return 'not_html'
            parser=Links()
            parser.feed(response.read(1000000).decode('utf-8',errors='replace'))
        return 'verified' if username.lower() in parser.names else 'backlink_missing'
    except Exception:
        return 'fetch_failed'


def verified(username):
    return verification_result(username)=='verified'
