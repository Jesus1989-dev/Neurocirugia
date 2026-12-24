"""Crea la primera cuenta administradora. Uso: python -m app.crear_admin usuario "Nombre completo" """
import getpass, sys
from .bd import BD, pool
from .seguridad import cifrar_clave, validar_clave_nueva

if __name__ == "__main__":
    usuario, nombre = sys.argv[1].lower(), sys.argv[2]
    clave = getpass.getpass("Contraseña temporal: "); validar_clave_nueva(clave)
    pool.open(wait=True)
    with pool.connection() as con:
        BD(con).ejecutar("INSERT INTO usuario (usuario, nombre, perfil, clave_hash) VALUES (%s,%s,'ADMIN_SISTEMA',%s)", usuario, nombre, cifrar_clave(clave))
    pool.close(); print("Cuenta creada. Pedirá cambiar la contraseña al entrar.")
