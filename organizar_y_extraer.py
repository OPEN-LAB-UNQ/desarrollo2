import os
import shutil
import argparse

ARCHIVOS_CLAVE = [
    'app.py',
    'db.py',
    'ia_grupal.py',
    'prompts_pedagogicos.py',
    'prompts.json',
    '.env',
    'requirements.txt',
    'mensajes_aulas.db',
    'mensajes_simple.db',
    'organizar_y_extraer.py'
]

CARPETAS_CLAVE = [
    'static',
    'templates',
    'uploads'
]

CARPETA_VIEJITO = 'viejito'
ARCHIVO_DUMP = 'proyecto_limpio_dump.txt'


def limpiar_directorio(dry_run=False):
    mover = []
    for item in os.listdir('.'):
        if item in (CARPETA_VIEJITO, '__pycache__', ARCHIVO_DUMP):
            continue
        if item not in ARCHIVOS_CLAVE and item not in CARPETAS_CLAVE:
            mover.append(item)

    if not mover:
        print("No hay elementos para mover.")
        return

    print("Se moverán los siguientes elementos a 'viejito/':")
    for item in mover:
        print(f"  {item}")

    if dry_run:
        print("\n[Dry-run] No se realizaron cambios.")
        return

    confirmacion = input("\n¿Confirmar? (s/N): ").strip().lower()
    if confirmacion != 's':
        print("Operación cancelada.")
        return

    os.makedirs(CARPETA_VIEJITO, exist_ok=True)
    for item in mover:
        destino = os.path.join(CARPETA_VIEJITO, item)
        try:
            shutil.move(item, destino)
            print(f"Movido: {item} -> {CARPETA_VIEJITO}/")
        except Exception as e:
            print(f"Error moviendo {item}: {e}")


def generar_dump():
    print(f"\nGenerando dump del proyecto en '{ARCHIVO_DUMP}'...")
    extensiones_validas = ('.py', '.html', '.css', '.js', '.json', '.txt', '.env')

    with open(ARCHIVO_DUMP, 'w', encoding='utf-8') as outfile:
        outfile.write("=== ESTRUCTURA Y CÓDIGO DEL PROYECTO LIMPIO ===\n\n")

        for archivo in ARCHIVOS_CLAVE:
            if os.path.isfile(archivo) and archivo.endswith(extensiones_validas):
                _escribir_contenido_archivo(archivo, outfile)

        for carpeta in CARPETAS_CLAVE:
            if os.path.isdir(carpeta):
                for root, _, files in os.walk(carpeta):
                    for file in files:
                        if file.endswith(extensiones_validas):
                            _escribir_contenido_archivo(os.path.join(root, file), outfile)

    print(f"¡Listo! El archivo '{ARCHIVO_DUMP}' fue generado con éxito.")


def _escribir_contenido_archivo(ruta_archivo, outfile):
    outfile.write(f"\n{'='*60}\n")
    outfile.write(f"ARCHIVO: {ruta_archivo}\n")
    outfile.write(f"{'='*60}\n")
    try:
        with open(ruta_archivo, 'r', encoding='utf-8') as infile:
            outfile.write(infile.read())
            outfile.write("\n")
    except Exception as e:
        outfile.write(f"[Error leyendo el archivo: {e}]\n")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Organiza y documenta el proyecto.")
    parser.add_argument('--dry-run', action='store_true', help="Muestra qué se movería sin hacer cambios.")
    parser.add_argument('--solo-dump', action='store_true', help="Solo genera el dump, sin mover archivos.")
    args = parser.parse_args()

    if not args.solo_dump:
        print("Iniciando organización del proyecto...")
        limpiar_directorio(dry_run=args.dry_run)

    if not args.dry_run:
        generar_dump()
