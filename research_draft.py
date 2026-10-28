"""Proyecto de investigación no iniciado: vista docente sin captación ni exportación.

No contiene opciones de activación, tablas de consentimiento ni manejadores POST.
Iniciar el proyecto requiere otra revisión e implementación explícita.
"""
from flask import request, render_template, jsonify
import account_auth

def register_research_draft(app):
    @app.before_request
    def protect_research_export():
        if request.endpoint != 'docente_exportar_investigacion':
            return None
        account = account_auth.current_account(ready=True)
        if not account or account['role'] != 'docente':
            return jsonify(error='No autorizado'), 403
        return jsonify(error='La investigación todavía no se inició. La exportación está desactivada; los registros históricos quedan excluidos.',
                       estado='proyecto_no_iniciado'), 409

    @app.route('/docente/investigacion/borrador', methods=['GET'])
    def research_consent_draft():
        account = account_auth.current_account(ready=True)
        if not account or account['role'] != 'docente':
            return jsonify(error='Vista disponible únicamente para revisión docente.'), 403
        return render_template('research_consent_draft.html')

    @app.after_request
    def protect_draft_response(response):
        if request.endpoint in ('research_consent_draft', 'docente_exportar_investigacion'):
            response.headers['Cache-Control'] = 'no-store, private'
            response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        return response
