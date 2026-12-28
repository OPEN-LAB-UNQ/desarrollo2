"""Rebuild es aditivo: no modifica entregas ni calificaciones."""
import json
import secrets
import hashlib
import rebuild_ia
import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from flask import Blueprint, abort, jsonify, redirect, render_template, request, session, url_for
from rebuild_guidance import (CONTROL_QUESTION, QUESTION_LABELS, GUIDE,
                              TRAJECTORY_FIELDS, reading_support, compose_feedback)

QUESTIONS = ['¿Cómo llegaste a tu propuesta y qué cambió durante el recorrido?',
 'Elegí una decisión: ¿qué alternativa descartaste, por qué y qué te haría revisarla?',
 'Describí qué cambiarías ante una nueva condición concreta indicada por el docente.']

def now():
    return datetime.now(timezone.utc).isoformat()

def parse_utc(value, naive_timezone='UTC'):
    """Normaliza para lectura; no modifica las fechas almacenadas."""
    if not value:
        return None
    try:
        parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=ZoneInfo(naive_timezone))
        return parsed.astimezone(timezone.utc)
    except (ValueError, TypeError, ZoneInfoNotFoundError):
        return None

def delivery_interval(attempt_date, delivery, legacy_timezone='America/Argentina/Buenos_Aires'):
    if not delivery:
        return 'No hay una entrega final registrada para esta actividad.'
    start = parse_utc(delivery.get('t'), legacy_timezone)
    end = parse_utc(attempt_date)
    if start is None or end is None:
        return 'No se puede calcular el intervalo: falta una fecha válida.'
    seconds = (end - start).total_seconds()
    if seconds < 0:
        return 'La última entrega final registrada es posterior a esta reconstrucción.'
    for unit, size in (('día', 86400), ('hora', 3600), ('minuto', 60)):
        count = int(seconds // size)
        if count:
            return 'Reconstrucción realizada {} {}{} después de la entrega.'.format(count, unit, 's' if count != 1 else '')
    return 'Reconstrucción realizada menos de un minuto después de la entrega.'

def ensure_schema(db):
    _ensure_base(db)
    rebuild_ia.ensure_schema(db)

def _ensure_base(db):
    with db() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS rebuild_config (session_id INTEGER PRIMARY KEY,
          enabled INTEGER NOT NULL DEFAULT 0, questions TEXT NOT NULL, updated_at TEXT NOT NULL, teacher TEXT NOT NULL)''')
        c.execute('''CREATE TABLE IF NOT EXISTS rebuild_attempts (id TEXT PRIMARY KEY,
          session_id INTEGER NOT NULL, caso_id INTEGER NOT NULL, alumno_id TEXT NOT NULL,
          questions TEXT NOT NULL, answers TEXT NOT NULL, created_at TEXT NOT NULL, config_version TEXT NOT NULL)''')
        c.execute('CREATE INDEX IF NOT EXISTS rebuild_attempts_context ON rebuild_attempts(session_id,alumno_id,created_at)')
        c.execute('''CREATE TABLE IF NOT EXISTS rebuild_feedback (id TEXT PRIMARY KEY,
          attempt_id TEXT NOT NULL REFERENCES rebuild_attempts(id), teacher TEXT NOT NULL,
          feedback TEXT NOT NULL, created_at TEXT NOT NULL)''')

def register_rebuild(app, db, student_context, teacher_access=None):
    bp = Blueprint('rebuild', __name__)
    app.config.setdefault('REBUILD_TIMEZONE', os.getenv('REBUILD_TIMEZONE', 'America/Argentina/Buenos_Aires'))
    # db.ahora() escribió entregas/mensajes sin offset en la hora local del servidor.
    app.config.setdefault('REBUILD_LEGACY_TIMEZONE', os.getenv('REBUILD_LEGACY_TIMEZONE', 'America/Argentina/Buenos_Aires'))

    @app.template_filter('rebuild_fecha')
    def format_date(value, legacy=False):
        parsed = parse_utc(value, app.config['REBUILD_LEGACY_TIMEZONE'] if legacy else 'UTC')
        if parsed is None:
            return 'Fecha no disponible'
        try:
            zone = ZoneInfo(app.config['REBUILD_TIMEZONE'])
        except (ZoneInfoNotFoundError, ValueError, TypeError):
            app.logger.warning('REBUILD_TIMEZONE inválida; se muestran las fechas en UTC.')
            return parsed.strftime('%d/%m/%Y %H:%M') + ' UTC'
        return parsed.astimezone(zone).strftime('%d/%m/%Y %H:%M')

    def draft_key(user, sid):
        return 'rebuild:' + hashlib.sha256(str(user).encode()).hexdigest() + ':' + str(sid)

    def error_page(error):
        messages = {
            400: 'No se pudo procesar la solicitud. Revisá los datos e intentá nuevamente.',
            403: 'No tenés permiso para realizar esta acción. Verificá tu sesión y tu rol.',
            404: 'No se encontró la página o el registro solicitado.',
            409: 'La información cambió o la solicitud ya fue procesada. Revisá antes de volver a enviar.',
        }
        # Preserve our Spanish descriptions, not Werkzeug's default English text.
        message = error.description if error.description != type(error).description else messages[error.code]
        return render_template('rebuild_error.html', status=error.code, message=message), error.code

    # Solo para las vistas de Rebuild. Un 404 de una URL inexistente no pasa por
    # el blueprint y conserva la respuesta por defecto de Flask.
    for code in (400, 403, 404, 409):
        bp.register_error_handler(code, error_page)
    def config(sid):
        with db() as c:
            r=c.execute('SELECT * FROM rebuild_config WHERE session_id=?',(sid,)).fetchone()
        return dict(r) if r else dict(enabled=0,questions=json.dumps(QUESTIONS),updated_at='',forma=None)

    def conversation(sid, user, token):
        return [m for m in rebuild_ia.mensajes(db, sid, user) if m['conversacion'] == token]

    def student_token(sid, user, forma):
        """Cada intento tiene su conversación; una sin enviar se retoma aunque se cierre la sesión."""
        if forma == rebuild_ia.CON_IA:
            with db() as c:
                pendiente = c.execute('''SELECT conversacion FROM rebuild_ia_mensajes WHERE session_id=? AND alumno_id=?
                    AND conversacion NOT IN (SELECT id FROM rebuild_attempts) ORDER BY created_at DESC LIMIT 1''',
                    (sid, user)).fetchone()
                actual = session.get('rebuild_attempt_token')
                ajeno = actual and c.execute('SELECT 1 FROM rebuild_ia_mensajes WHERE conversacion=?', (actual,)).fetchone()
            if pendiente:
                session['rebuild_attempt_token'] = pendiente['conversacion']
            elif ajeno:
                session.pop('rebuild_attempt_token', None)
        return session.setdefault('rebuild_attempt_token', secrets.token_hex(24))

    @app.context_processor
    def rebuild_link():
        enabled=False; forma=None
        if session.get('rol')=='alumno' and session.get('session_id'):
            cfg=config(session['session_id'])
            enabled=bool(cfg['enabled']); forma=rebuild_ia.ETIQUETAS.get(cfg['forma'])
        return {'rebuild_enabled':enabled, 'rebuild_forma':forma, 'rebuild_formas':rebuild_ia.FORMAS,
                'rebuild_etiquetas':rebuild_ia.ETIQUETAS, 'rebuild_marcas':rebuild_ia.MARCAS, 'rebuild_control_question':CONTROL_QUESTION,
                'rebuild_question_labels':QUESTION_LABELS, 'rebuild_guide':GUIDE,
                'rebuild_trajectory_fields':TRAJECTORY_FIELDS}

    @bp.route('/rebuild',methods=['GET','POST'])
    def home():
        user=session.get('username'); role=session.get('rol'); teacher=role=='docente'
        if not user or role not in ('alumno','docente'): abort(403)
        session.setdefault('rebuild_csrf',secrets.token_hex(32))
        posted = request.method == 'POST'
        # Siempre conservar el cuarto campo si llegó de una versión anterior del
        # formulario, incluso si el docente acaba de desactivar esa pregunta.
        answers = [request.form.get('a'+str(i), '') for i in range(4)] if posted and not teacher else ['', '', '', '']
        csrf_valid = not posted or secrets.compare_digest(request.form.get('csrf','').encode('utf-8'),session['rebuild_csrf'].encode('utf-8'))
        if teacher and not csrf_valid: abort(403, 'La sesión del formulario venció. Volvé a abrirlo e intentá nuevamente.')
        with db() as c:
            activities=[a for a in (dict(r) for r in c.execute('SELECT id,caso_id,titulo FROM sesiones_actividad ORDER BY id DESC').fetchall())
                        if teacher_access is None or teacher_access(a['id'],'ver')] if teacher else []
        if teacher and not activities and not posted and not request.args.get('session_id'):
            return render_template('rebuild.html', teacher=True, activities=[], attempts=[], selected=None)
        if teacher:
            try: sid=int(request.values.get('session_id') or session.get('session_id') or (activities[0]['id'] if activities else 0))
            except ValueError: abort(400)
            # Permiso sobre la actividad elegida: ver para consultar, editar para configurar o devolver.
            if teacher_access is not None and not teacher_access(sid, 'editar' if posted else 'ver'): abort(403)
        else:
            _,_,sid=student_context()
        with db() as c:
            row=c.execute('SELECT id,caso_id,titulo FROM sesiones_actividad WHERE id=?',(sid,)).fetchone()
        if not row and (teacher or not posted): abort(404, 'No se encontró una actividad disponible.')
        activity=dict(row) if row else dict(id=sid or 0,caso_id=None,titulo='Actividad no disponible')
        cfg=config(sid) if row else dict(enabled=0,questions=json.dumps(QUESTIONS),updated_at='',forma=None)
        current_questions=json.loads(cfg['questions'])

        def student_error(message, status, disabled=False):
            # Never query a posted activity id: the current assignment is authoritative.
            form_sid = request.form.get('session_id', str(sid or 0))
            if not form_sid.isdigit() or len(form_sid) > 20:
                form_sid = str(sid or 0)
            session.setdefault('rebuild_attempt_token', secrets.token_hex(24))
            error_questions=list(current_questions)
            if len(error_questions)==3 and answers[3]:
                error_questions.append('Respuesta conservada de la pregunta de control anterior (ya no activa). Copiala antes de continuar.')
            conversacion=conversation(sid, user, session['rebuild_attempt_token']) if row else []
            return render_template('rebuild.html', teacher=False, activity=activity, activities=[], cfg=cfg,
                conversacion=conversacion, sueltas=[],
                questions=error_questions, attempts=[], selected=None, history=[], delivery=None,
                csrf=session['rebuild_csrf'], attempt_token=session['rebuild_attempt_token'],
                answers=answers, confirmed=request.form.get('confirmed') == 'on', error=message,
                form_disabled=disabled or not cfg['enabled'], form_sid=form_sid, posted=True,
                draft_key=draft_key(user, form_sid), saved_draft=None), status

        if not teacher and posted:
            if not csrf_valid:
                return student_error('La sesión del formulario venció. Conservamos tus respuestas; revisalas antes de volver a enviar.', 403)
            if not row or not sid:
                return student_error('Tu actividad ya no está disponible. Conservamos tus respuestas. Consultá al docente antes de continuar.', 403, True)
            if request.form.get('session_id') != str(sid):
                return student_error('Cambió la actividad en otra pestaña. Tus respuestas siguen aquí y pertenecen a la actividad anterior. Volvé a seleccionarla en Desarrollo2 antes de enviar; no se trasladaron a la actividad actual.', 409, True)
        if request.method=='POST':
            action=request.form.get('action')
            if teacher and action=='config':
                questions=[request.form.get('q'+str(i),'').strip() for i in range(3)]
                if request.form.get('control_enabled')=='on':
                    questions.append(request.form.get('q3',CONTROL_QUESTION).strip())
                if any(not x or len(x)>3000 for x in questions): abort(400,'Completá las consignas habilitadas, hasta 3000 caracteres cada una.')
                enabled=int(request.form.get('enabled')=='on')
                forma=request.form.get('forma') or cfg['forma'] or rebuild_ia.SIN_ASISTENCIA
                if forma not in rebuild_ia.ETIQUETAS: abort(400,'Elegí la forma de reconstrucción.')
                if enabled and questions[2]==QUESTIONS[2]: abort(400,'Definí un cambio concreto en la tercera consigna antes de habilitar.')
                if cfg['enabled'] == enabled and json.loads(cfg['questions']) == questions and cfg['forma'] == forma:
                    return redirect(url_for('rebuild.home', session_id=sid))
                with db() as c:
                    c.execute('''INSERT INTO rebuild_config(session_id,enabled,questions,updated_at,teacher,forma) VALUES(?,?,?,?,?,?)
                    ON CONFLICT (session_id) DO UPDATE SET enabled=excluded.enabled,questions=excluded.questions,
                    updated_at=excluded.updated_at,teacher=excluded.teacher,forma=excluded.forma
                    WHERE rebuild_config.enabled <> excluded.enabled OR rebuild_config.questions <> excluded.questions
                    OR rebuild_config.forma <> excluded.forma''',(sid,enabled,json.dumps(questions,ensure_ascii=False),now(),user,forma))
            elif not teacher and action=='submit':
                if not cfg['enabled']: return student_error('Rebuild no está habilitado para esta actividad. Conservamos tus respuestas para que puedas retomarlas cuando se habilite.', 403, True)
                if request.form.get('config_version')!=cfg['updated_at']: return student_error('Cambiaron las consignas. Mostramos las nuevas y conservamos tus respuestas: revisá si siguen correspondiendo antes de enviarlas.', 409)
                if request.form.get('confirmed')!='on': return student_error('Confirmá las condiciones de trabajo. Tus respuestas se conservan.', 400)
                clean_answers=[x.strip() for x in answers[:len(current_questions)]]
                if len(current_questions)==3 and answers[3].strip():
                    return student_error('La pregunta de control ya no está activa. Conservamos su respuesta: copiala antes de vaciar ese campo y volver a enviar las tres consignas vigentes.', 409)
                if any(not x or len(x)>20000 for x in clean_answers): return student_error('Completá las respuestas habilitadas, hasta 20000 caracteres cada una. Conservamos lo que escribiste.', 400)
                token=request.form.get('attempt_token','')
                if not token or token!=session.get('rebuild_attempt_token'): return student_error('El formulario ya fue enviado o cambió. Conservamos tus respuestas; revisá tus intentos antes de realizar un nuevo envío.', 409)
                forma=cfg['forma']; attempt_id=token
                if forma==rebuild_ia.SIN_ASISTENCIA and conversation(sid, user, token):
                    # Una conversación previa con IA no se adjunta a un intento sin asistencia.
                    attempt_id=hashlib.sha256((token+':sin').encode()).hexdigest()[:48]
                with db() as c:
                    result=c.execute('''INSERT INTO rebuild_attempts(id,session_id,caso_id,alumno_id,questions,answers,created_at,config_version,forma)
                    VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT (id) DO NOTHING''',(attempt_id,sid,activity['caso_id'],user,cfg['questions'],json.dumps(clean_answers,ensure_ascii=False),now(),cfg['updated_at'],forma))
                if result.rowcount == 0:
                    return student_error('Este envío ya fue registrado. Conservamos tus respuestas; revisá tus intentos antes de reenviar.', 409)
                session.pop('rebuild_attempt_token',None)
                session['rebuild_saved_draft'] = {'key': draft_key(user, sid), 'token': token}
            elif teacher and action=='feedback':
                aid=request.form.get('attempt_id','')
                try:
                    feedback=compose_feedback(request.form)
                except ValueError as error:
                    abort(400,str(error))
                with db() as c:
                    if not c.execute('SELECT id FROM rebuild_attempts WHERE id=? AND session_id=?',(aid,sid)).fetchone(): abort(404)
                    c.execute('INSERT INTO rebuild_feedback(id,attempt_id,teacher,feedback,created_at) VALUES(?,?,?,?,?)',(secrets.token_hex(16),aid,user,feedback,now()))
            else:
                if not teacher: return student_error('No se pudo reconocer la acción solicitada. Conservamos tus respuestas.', 400)
                abort(403)
            return redirect(url_for('rebuild.home',session_id=sid) if teacher else url_for('rebuild.home'))
        with db() as c:
            sql='SELECT * FROM rebuild_attempts WHERE session_id=?'; params=[sid]
            if not teacher: sql+=' AND alumno_id=?'; params.append(user)
            attempts=[dict(r) for r in c.execute(sql+' ORDER BY created_at DESC',tuple(params)).fetchall()]
            for a in attempts:
                a['pairs']=list(zip(json.loads(a['questions']),json.loads(a['answers'])))
                a['feedbacks']=[dict(r) for r in c.execute('SELECT * FROM rebuild_feedback WHERE attempt_id=? ORDER BY created_at',(a['id'],)).fetchall()]
        todos=rebuild_ia.mensajes(db, sid, None if teacher else user)
        enviados={a['id'] for a in attempts}
        for a in attempts:
            a['conversacion']=[m for m in todos if m['conversacion']==a['id']]
            a['ia_previa']=a['forma']==rebuild_ia.SIN_ASISTENCIA and any(
                m['alumno_id']==a['alumno_id'] and m['created_at']<a['created_at'] for m in todos)
        sueltas={}
        if teacher:
            for m in todos:
                if m['conversacion'] not in enviados:
                    sueltas.setdefault((m['alumno_id'],m['conversacion']),[]).append(m)
        selected=next((a for a in attempts if a['id']==request.args.get('attempt')),None) if teacher else None
        history=[]; delivery=None; interval=None; support=[]
        if selected:
            with db() as c:
                params=(selected['alumno_id'],activity['caso_id'],sid)
                history=[dict(r) for r in c.execute('SELECT * FROM mensajes WHERE alumno_id=? AND caso_id=? AND session_id=? ORDER BY t,id',params).fetchall()]
                r=c.execute('SELECT contenido_entrega,t FROM entregas_finales WHERE alumno_id=? AND caso_id=? AND session_id=? ORDER BY t DESC LIMIT 1',params).fetchone()
                delivery=dict(r) if r else None
            interval=delivery_interval(selected['created_at'],delivery,app.config['REBUILD_LEGACY_TIMEZONE'])
            support=reading_support(history,selected['alumno_id'])
        conversacion=[]
        if not teacher:
            token=student_token(sid, user, cfg['forma'])
            conversacion=[m for m in todos if m['conversacion']==token]
        return render_template('rebuild.html',conversacion=conversacion,sueltas=list(sueltas.items()),teacher=teacher,activity=activity,activities=activities,cfg=cfg,
            questions=json.loads(cfg['questions']),attempts=attempts,selected=selected,history=history,
            delivery=delivery,csrf=session['rebuild_csrf'],attempt_token=session.get('rebuild_attempt_token'),
            answers=answers, confirmed=False, error=None, form_disabled=False, form_sid=sid, posted=False,
            draft_key=draft_key(user,sid), saved_draft=session.pop('rebuild_saved_draft',None) if not teacher else None,
            interval=interval,support=support)
    def api_context():
        """Estudiante, actividad propia, forma «con IA» vigente y conversación en curso."""
        user=session.get('username')
        if not user or session.get('rol')!='alumno': abort(403)
        data=request.get_json(silent=True)
        if not isinstance(data, dict): abort(400)
        if not secrets.compare_digest(str(data.get('csrf','')).encode(), str(session.get('rebuild_csrf','')).encode()) or not session.get('rebuild_csrf'):
            return None, ('La sesión del formulario venció. Actualizá la página.', 403)
        _,caso_id,sid=student_context()
        if not sid or str(data.get('session_id'))!=str(sid):
            return None, ('Cambió la actividad en otra pestaña. Actualizá la página.', 409)
        cfg=config(sid)
        if not cfg['enabled'] or cfg['forma']!=rebuild_ia.CON_IA:
            return None, ('La reconstrucción con IA no está habilitada en esta actividad.', 403)
        if data.get('config_version')!=cfg['updated_at']:
            return None, ('Cambió la configuración. Actualizá la página antes de seguir.', 409)
        token=session.get('rebuild_attempt_token')
        with db() as c:
            enviada=c.execute('SELECT id FROM rebuild_attempts WHERE id=?',(token,)).fetchone()
        if not token or data.get('conversacion')!=token or enviada:
            return None, ('Esta conversación ya se cerró. Actualizá la página.', 409)
        return (user, caso_id, sid, cfg, token, data), None

    @bp.route('/rebuild/ia',methods=['POST'])
    def ask():
        context, error = api_context()
        if error: return jsonify(error=error[0]), error[1]
        user, caso_id, sid, cfg, token, data = context
        texto=str(data.get('mensaje') or '').strip()
        if not texto or len(texto)>rebuild_ia.MAX_MENSAJE:
            return jsonify(error='Escribí un mensaje de hasta {} caracteres.'.format(rebuild_ia.MAX_MENSAJE)), 400
        previos=conversation(sid, user, token)
        if sum(1 for m in previos if m['rol']=='estudiante')>=rebuild_ia.MAX_TURNOS:
            return jsonify(error='Llegaste al máximo de {} mensajes de esta conversación. Podés enviar tu reconstrucción.'.format(rebuild_ia.MAX_TURNOS)), 429
        services=app.config.get('REBUILD_IA')
        if not services: return jsonify(error='La IA no está disponible en esta instalación.'), 503
        bloqueo=services['bloqueo'](user, caso_id, sid, texto)
        if bloqueo: return jsonify(error=bloqueo[0]), bloqueo[1]
        try:
            fragmentos=services['bibliografia'](sid, texto)
        except Exception:
            app.logger.exception('No se pudo leer la bibliografía; se sigue sin ella')
            fragmentos=[]
        mensaje_id=rebuild_ia.guardar_mensaje(db, sid, user, token, 'estudiante', texto, fragmentos)
        modelo=rebuild_ia.mensajes_para_modelo(services['caso'](caso_id) or {}, json.loads(cfg['questions']),
                                                conversation(sid, user, token), fragmentos)
        try:
            respuesta=rebuild_ia.responder_sin_copiar(
                lambda m: services['responder'](user, sid, m), modelo, fragmentos)
        except Exception:
            app.logger.exception('La IA de reconstrucción no respondió')
            return jsonify(error='Tu mensaje quedó registrado, pero la IA no pudo responder. Probá de nuevo en unos minutos.', mensaje_id=mensaje_id), 502
        respuesta_id=rebuild_ia.guardar_mensaje(db, sid, user, token, 'ia', respuesta)
        return jsonify(ok=True, mensaje_id=mensaje_id, respuesta={'id':respuesta_id,'contenido':respuesta})

    @bp.route('/rebuild/marca',methods=['POST'])
    def mark():
        context, error = api_context()
        if error: return jsonify(error=error[0]), error[1]
        user, _, sid, _, token, data = context
        marca=data.get('marca'); nota=str(data.get('nota') or '').strip()
        if marca not in rebuild_ia.MARCAS or len(nota)>500: return jsonify(error='Marca no válida.'), 400
        if not any(m['id']==data.get('mensaje_id') and m['rol']=='ia' for m in conversation(sid, user, token)):
            return jsonify(error='No se encontró esa respuesta.'), 404
        rebuild_ia.guardar_marca(db, data['mensaje_id'], marca, nota)
        return jsonify(ok=True)

    app.register_blueprint(bp)
