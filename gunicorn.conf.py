"""Liberar conexiones persistentes después del plazo de cierre de Gunicorn."""
import socket


def worker_exit(server, worker):
    # gthread ya dejó de aceptar conexiones y esperó graceful_timeout.
    # Los WebSockets indefinidos no deben bloquear el join de ThreadPoolExecutor.
    sio = getattr(getattr(worker, 'wsgi', None), 'extensions', {}).get('socketio')
    if sio:
        engine = sio.server.eio
        if engine.service_task_event:
            engine.service_task_event.set()
        for client in list(engine.sockets.values()):
            try:
                client.close(wait=False, reason=engine.reason.SERVER_DISCONNECT)
            except Exception:
                worker.log.exception('Error cerrando conexión Engine.IO al salir')
    for future in list(getattr(worker, 'futures', ())):
        conn = getattr(future, 'conn', None)
        sock = getattr(conn, 'sock', None)
        if sock:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
    worker.log.info('Cierre de conexiones persistentes completado')


def worker_int(worker):
    # worker_exit corre recién al terminar el plazo graceful; worker_int corre
    # al recibir la señal de apagado, que es cuando hay que soltar los sockets.
    worker_exit(None, worker)
