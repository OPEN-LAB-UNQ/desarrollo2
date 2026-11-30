"""Clientes de prueba que envían Origin como los formularios del navegador."""
def same_origin_client(app):
    client = app.test_client()
    client.environ_base['HTTP_ORIGIN'] = 'http://localhost'
    return client
