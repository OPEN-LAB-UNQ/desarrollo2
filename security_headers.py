"""CSP for trusted templates: per-response script nonces and exact legacy handler hashes.

Never derive allowed code from rendered/user-provided HTML. Dynamic handlers are
external listeners; only literal handlers in repository templates are allowlisted.
"""
import base64, hashlib, html, re, secrets
from pathlib import Path
from flask import g, request
from jinja2.ext import Extension

def digest(text):
    return "'sha256-"+base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()+"'"

class ScriptNonce(Extension):
    def preprocess(self, source, name, filename=None):
        if name and name.endswith('.html'):
            source=re.sub(r'<script\b(?![^>]*\bnonce=)', '<script nonce="{{ csp_nonce }}"', source, flags=re.I)
            source=re.sub(r'(<form\b[^>]*\bmethod\s*=\s*[\x27\"]post[\x27\"][^>]*>)',
                          r'\1<input type="hidden" name="_csrf" value="{{ csrf_token }}">', source, flags=re.I)
        return source

def register_security_headers(app):
    root=Path(app.root_path)
    attrs=set(); scripts=set()
    for p in (root/'templates').glob('*.html'):
        source=p.read_text()
        for m in re.finditer(r'\bon\w+\s*=\s*"([^"\n]*)"',source):
            code=html.unescape(m.group(1))
            if '{{' not in code and '{%' not in code:attrs.add(digest(code))
    for p in (root/'static').rglob('*.html'):
        for m in re.finditer(r'<script\b[^>]*>(.*?)</script>',p.read_text(),re.S|re.I):
            if m.group(1).strip():scripts.add(digest(m.group(1)))
    app.jinja_env.add_extension(ScriptNonce)
    def nonce():
        if not getattr(g,'csp_nonce',None):g.csp_nonce=secrets.token_urlsafe(24)
        return g.csp_nonce
    @app.before_request
    def security_nonce():nonce()
    @app.context_processor
    def security_context():return {'csp_nonce':nonce()}
    @app.after_request
    def hardened_browser_policy(response):
        # Jan opens loopback connections only after its existing role/activity gate.
        old=response.headers.get('Content-Security-Policy','')
        connect="connect-src 'self'"
        if "connect-src 'self' http://127.0.0.1:* http://localhost:*;" in old:
            connect+=' http://127.0.0.1:* http://localhost:*'
        response.headers['Content-Security-Policy']=(
            "default-src 'self'; script-src 'self' 'nonce-"+nonce()+"' "+' '.join(sorted(scripts))+"; "
            "script-src-attr 'unsafe-hashes' "+' '.join(sorted(attrs))+"; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; "+connect+"; "
            "object-src 'none'; frame-ancestors 'self'; base-uri 'self'; form-action 'self'"
        )
        if response.mimetype=='text/html':response.headers['Cache-Control']='no-store, private'
        return response
