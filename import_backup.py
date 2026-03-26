#!/usr/bin/env python3
"""
Script para importar el backup MySQL en la base de datos domsuplies (Flask).
1. Elimina todos los datos y tablas de la base de datos
2. Importa doms_backup_20260323_181318.sql
"""
import os
import sys
import subprocess
from pathlib import Path

# Ruta al backup (relativa a este script o absoluta)
SCRIPT_DIR = Path(__file__).resolve().parent
BACKUP_FILE = SCRIPT_DIR.parent / "domsuplies" / "doms_backup_20260323_181318.sql"

# Cargar configuración Flask
sys.path.insert(0, str(SCRIPT_DIR))
os.chdir(SCRIPT_DIR)
from dotenv import load_dotenv
load_dotenv()

DATABASE_URL = os.getenv('DATABASE_URL', 'mysql+pymysql://root@localhost/domsuplies')


def parse_db_url(url):
    """Extrae host, user, password, database de la URL."""
    # mysql+pymysql://user:pass@host:port/database
    import re
    m = re.match(r'mysql\+pymysql://([^:]+):?([^@]*)@([^:/]+):?(\d*)/(\w+)', url)
    if m:
        user, password, host, port, database = m.groups()
        return {'user': user, 'password': password or '', 'host': host, 'port': port or '3306', 'database': database}
    m = re.match(r'mysql\+pymysql://([^@]+)@([^:/]+):?(\d*)/(\w+)', url)
    if m:
        user, host, port, database = m.groups()
        return {'user': user, 'password': '', 'host': host, 'port': port or '3306', 'database': database}
    raise ValueError(f"URL no reconocida: {url}")


def drop_and_recreate_db(params):
    """Elimina y recrea la base de datos."""
    try:
        import pymysql
    except ImportError:
        print("Error: Necesitas instalar pymysql: pip install pymysql")
        sys.exit(1)

    conn = pymysql.connect(
        host=params['host'],
        user=params['user'],
        password=params['password'] or None,
        port=int(params['port']),
    )
    try:
        with conn.cursor() as cur:
            cur.execute("SET FOREIGN_KEY_CHECKS = 0")
            cur.execute(f"DROP DATABASE IF EXISTS `{params['database']}`")
            cur.execute(f"CREATE DATABASE `{params['database']}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            cur.execute("SET FOREIGN_KEY_CHECKS = 1")
            conn.commit()
        print(f"Base de datos '{params['database']}' eliminada y recreada correctamente.")
    finally:
        conn.close()


def import_with_mysql_cli(params):
    """Importa usando el cliente mysql de línea de comandos."""
    mysql_paths = [
        Path("mysql"),
        Path("C:/xampp/mysql/bin/mysql.exe"),
        Path("C:/Program Files/MySQL/MySQL Server 8.0/bin/mysql.exe"),
        Path("C:/Program Files/MySQL/MySQL Server 5.7/bin/mysql.exe"),
        Path("/usr/bin/mysql"),
    ]

    mysql_exe = None
    for p in mysql_paths:
        try:
            if subprocess.run([str(p), "--version"], capture_output=True, timeout=5).returncode == 0:
                mysql_exe = str(p)
                break
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue

    if not mysql_exe:
        # Último intento: mysql en PATH
        mysql_exe = "mysql"

    cmd = [
        mysql_exe,
        "-h", params['host'],
        "-u", params['user'],
        "-P", params['port'],
    ]
    if params['password']:
        cmd.extend(["-p" + params['password']])
    cmd.append(params['database'])

    print(f"Importando {BACKUP_FILE.name}... (puede tardar varios minutos)")
    with open(BACKUP_FILE, "r", encoding="utf-8", errors="replace") as f:
        proc = subprocess.Popen(
            cmd,
            stdin=f,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        stdout, stderr = proc.communicate(timeout=600)  # 10 min timeout

    if proc.returncode != 0:
        print(f"Error al importar: {stderr}")
        return False
    print("Importación completada correctamente.")
    return True


def import_with_pymysql(params):
    """Importa ejecutando SQL con pymysql (alternativa si no hay mysql CLI)."""
    import pymysql

    conn = pymysql.connect(
        host=params['host'],
        user=params['user'],
        password=params['password'] or None,
        database=params['database'],
        port=int(params['port']),
        charset='utf8mb4',
    )

    sql = BACKUP_FILE.read_text(encoding="utf-8", errors="replace")
    # Eliminar comentarios que pueden causar problemas
    lines = []
    in_comment = False
    for line in sql.split("\n"):
        s = line.strip()
        if s.startswith("/*!"):
            in_comment = True
        if not in_comment and not s.startswith("--") and s:
            lines.append(line)
        if "*/" in line:
            in_comment = False

    sql_clean = "\n".join(lines)
    statements = []
    current = []
    in_string = False
    quote_char = None
    i = 0
    n = len(sql_clean)

    while i < n:
        c = sql_clean[i]
        if not in_string:
            if c in ("'", '"') and (i == 0 or sql_clean[i-1] != "\\"):
                in_string = True
                quote_char = c
                current.append(c)
            elif c == ";" and not in_string:
                current.append(c)
                stmt = "".join(current).strip()
                if stmt and not stmt.startswith("--"):
                    statements.append(stmt)
                current = []
            else:
                current.append(c)
        else:
            current.append(c)
            if c == quote_char and (i == 0 or sql_clean[i-1] != "\\"):
                in_string = False
        i += 1

    if current:
        stmt = "".join(current).strip()
        if stmt:
            statements.append(stmt)

    print(f"Ejecutando {len(statements)} sentencias...")
    with conn.cursor() as cur:
        for j, stmt in enumerate(statements):
            try:
                cur.execute(stmt)
            except Exception as e:
                # Ignorar SET, LOCK, UNLOCK que pueden fallar
                if not any(s in stmt.upper() for s in ("SET ", "LOCK ", "UNLOCK ", "DISABLE KEYS", "ENABLE KEYS")):
                    print(f"  Advertencia #{j+1}: {str(e)[:80]}")
    conn.commit()
    conn.close()
    print("Importación completada.")
    return True


def main():
    if not BACKUP_FILE.exists():
        print(f"Error: No existe el archivo de backup: {BACKUP_FILE}")
        sys.exit(1)

    print("=== Importación backup MySQL para Flask (domsuplies) ===\n")
    params = parse_db_url(DATABASE_URL)
    print(f"Base de datos: {params['database']} en {params['host']}:{params['port']}")
    print(f"Usuario: {params['user']}\n")

    # 1. Eliminar y recrear BD
    drop_and_recreate_db(params)

    # 2. Importar backup
    if not import_with_mysql_cli(params):
        print("\nIntentando importar con pymysql (sin cliente mysql)...")
        import_with_pymysql(params)

    print("\n¡Listo! La base de datos está lista para la aplicación Flask.")


if __name__ == "__main__":
    main()
