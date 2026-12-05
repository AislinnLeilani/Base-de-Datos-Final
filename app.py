from datetime import datetime
from flask import Flask, render_template, request, jsonify
import mysql.connector

app = Flask(__name__)

DB_SERVER = {
    'host': 'localhost',
    'user': 'root',
    'password': '',        # Cambia si tu MySQL tiene contraseña
    'charset': 'utf8mb4'
}

DB_NAME = 'vetcare_pos'

def get_db():
    return mysql.connector.connect(database=DB_NAME, **DB_SERVER)

# ==========================================================
# INICIALIZACIÓN AUTOMÁTICA EN 3ERA FORMA NORMAL (3FN ESTRICTA)
# ==========================================================
def init_db():
    conn = mysql.connector.connect(**DB_SERVER)
    cur = conn.cursor()

    # Si existe una BD anterior sin la tabla 'categorias_catalogo' (esquema previo a 3FN estricta),
    # se reconstruye limpia una única vez.
    cur.execute("""
        SELECT COUNT(*) FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = %s
    """, (DB_NAME,))
    total_tablas = cur.fetchone()[0]

    if total_tablas > 0:
        cur.execute("""
            SELECT COUNT(*) FROM information_schema.TABLES
            WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'categorias_catalogo'
        """, (DB_NAME,))
        es_3fn_estricta = cur.fetchone()[0] > 0
        if not es_3fn_estricta:
            cur.execute(f"DROP DATABASE IF EXISTS `{DB_NAME}`")

    cur.execute(f"""
        CREATE DATABASE IF NOT EXISTS `{DB_NAME}`
        DEFAULT CHARACTER SET utf8mb4
        COLLATE utf8mb4_unicode_ci
    """)
    cur.execute(f"USE `{DB_NAME}`")

    # 1. USUARIOS
    cur.execute("""
        CREATE TABLE IF NOT EXISTS `usuarios` (
          `id` INT(10) UNSIGNED NOT NULL AUTO_INCREMENT,
          `usuario` VARCHAR(50) NOT NULL,
          `password` VARCHAR(255) NOT NULL,
          `nombre` VARCHAR(100) NOT NULL,
          `rol` ENUM('Administrador','Veterinario','Caja','Inventario') NOT NULL,
          `activo` TINYINT(1) NOT NULL DEFAULT 1,
          `creado_en` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
          `actualizado_en` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (`id`),
          UNIQUE KEY `uk_usuarios_usuario` (`usuario`)
        ) ENGINE=InnoDB
    """)

    # 2. CLIENTES
    cur.execute("""
        CREATE TABLE IF NOT EXISTS `clientes` (
          `id` INT(10) UNSIGNED NOT NULL AUTO_INCREMENT,
          `nombre` VARCHAR(120) NOT NULL,
          `telefono` VARCHAR(25) NOT NULL,
          `email` VARCHAR(120) DEFAULT NULL,
          `direccion` VARCHAR(255) DEFAULT NULL,
          `creado_en` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
          `actualizado_en` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (`id`),
          KEY `idx_clientes_telefono` (`telefono`)
        ) ENGINE=InnoDB
    """)

    # 3. MASCOTAS
    cur.execute("""
        CREATE TABLE IF NOT EXISTS `mascotas` (
          `id` INT(10) UNSIGNED NOT NULL AUTO_INCREMENT,
          `cliente_id` INT(10) UNSIGNED NOT NULL,
          `nombre` VARCHAR(80) NOT NULL,
          `especie` ENUM('perro','gato','ave','roedor','reptil','otro') NOT NULL,
          `raza` VARCHAR(80) DEFAULT NULL,
          `sexo` ENUM('macho','hembra','desconocido') NOT NULL DEFAULT 'desconocido',
          `fecha_nacimiento` DATE DEFAULT NULL,
          `peso_kg` DECIMAL(5,2) DEFAULT NULL,
          `creado_en` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
          `actualizado_en` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (`id`),
          KEY `idx_mascotas_cliente` (`cliente_id`),
          CONSTRAINT `fk_mascotas_cliente` FOREIGN KEY (`cliente_id`) REFERENCES `clientes` (`id`)
            ON DELETE RESTRICT ON UPDATE CASCADE
        ) ENGINE=InnoDB
    """)

    # 4. CATEGORIAS_CATALOGO (Elimina dependencia transitiva categoria -> tipo)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS `categorias_catalogo` (
          `id` TINYINT(3) UNSIGNED NOT NULL AUTO_INCREMENT,
          `nombre` VARCHAR(40) NOT NULL,
          `tipo` ENUM('producto','servicio') NOT NULL,
          PRIMARY KEY (`id`),
          UNIQUE KEY `uk_cat_nombre` (`nombre`)
        ) ENGINE=InnoDB
    """)

    # 5. CATÁLOGO (Solo referencia categoria_id)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS `catalogo` (
          `id` INT(10) UNSIGNED NOT NULL AUTO_INCREMENT,
          `categoria_id` TINYINT(3) UNSIGNED NOT NULL,
          `codigo` VARCHAR(20) NOT NULL,
          `nombre` VARCHAR(150) NOT NULL,
          `precio` DECIMAL(10,2) NOT NULL,
          `stock` INT(11) DEFAULT NULL,
          `duracion_min` SMALLINT(5) UNSIGNED DEFAULT NULL,
          `activo` TINYINT(1) NOT NULL DEFAULT 1,
          `creado_en` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
          `actualizado_en` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (`id`),
          UNIQUE KEY `uk_catalogo_codigo` (`codigo`),
          KEY `idx_catalogo_categoria` (`categoria_id`),
          CONSTRAINT `fk_catalogo_categoria` FOREIGN KEY (`categoria_id`) REFERENCES `categorias_catalogo` (`id`)
            ON DELETE RESTRICT ON UPDATE CASCADE
        ) ENGINE=InnoDB
    """)

    # 6. CITAS
    cur.execute("""
        CREATE TABLE IF NOT EXISTS `citas` (
          `id` INT(10) UNSIGNED NOT NULL AUTO_INCREMENT,
          `mascota_id` INT(10) UNSIGNED NOT NULL,
          `servicio_id` INT(10) UNSIGNED NOT NULL,
          `veterinario_id` INT(10) UNSIGNED NOT NULL,
          `fecha_hora` DATETIME NOT NULL,
          `motivo_clinico` TEXT NOT NULL,
          `diagnostico_notas` TEXT DEFAULT NULL,
          `estado` ENUM('pendiente','en_consulta','completada','cancelada') NOT NULL DEFAULT 'pendiente',
          `creado_en` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
          `actualizado_en` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (`id`),
          KEY `idx_citas_agenda_vet` (`veterinario_id`, `fecha_hora`),
          KEY `idx_citas_mascota` (`mascota_id`),
          KEY `idx_citas_servicio` (`servicio_id`),
          CONSTRAINT `fk_citas_mascota` FOREIGN KEY (`mascota_id`) REFERENCES `mascotas` (`id`)
            ON DELETE RESTRICT ON UPDATE CASCADE,
          CONSTRAINT `fk_citas_servicio` FOREIGN KEY (`servicio_id`) REFERENCES `catalogo` (`id`)
            ON DELETE RESTRICT ON UPDATE CASCADE,
          CONSTRAINT `fk_citas_veterinario` FOREIGN KEY (`veterinario_id`) REFERENCES `usuarios` (`id`)
            ON DELETE RESTRICT ON UPDATE CASCADE
        ) ENGINE=InnoDB
    """)

    # 7. VENTAS (Sin columnas derivadas subtotal, iva, total, cambio)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS `ventas` (
          `id` INT(10) UNSIGNED NOT NULL AUTO_INCREMENT,
          `folio` VARCHAR(25) NOT NULL,
          `fecha` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          `usuario_id` INT(10) UNSIGNED NOT NULL,
          `cliente_id` INT(10) UNSIGNED NOT NULL,
          `mascota_id` INT(10) UNSIGNED DEFAULT NULL,
          `cita_id` INT(10) UNSIGNED DEFAULT NULL,
          `metodo_pago` ENUM('efectivo','tarjeta','transferencia') NOT NULL,
          `recibido` DECIMAL(10,2) NOT NULL,
          `creado_en` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
          `actualizado_en` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (`id`),
          UNIQUE KEY `uk_ventas_folio` (`folio`),
          KEY `idx_ventas_fecha` (`fecha`),
          KEY `idx_ventas_usuario` (`usuario_id`),
          KEY `idx_ventas_cliente` (`cliente_id`),
          KEY `idx_ventas_mascota` (`mascota_id`),
          KEY `idx_ventas_cita` (`cita_id`),
          CONSTRAINT `fk_ventas_usuario` FOREIGN KEY (`usuario_id`) REFERENCES `usuarios` (`id`)
            ON DELETE RESTRICT ON UPDATE CASCADE,
          CONSTRAINT `fk_ventas_cliente` FOREIGN KEY (`cliente_id`) REFERENCES `clientes` (`id`)
            ON DELETE RESTRICT ON UPDATE CASCADE,
          CONSTRAINT `fk_ventas_mascota` FOREIGN KEY (`mascota_id`) REFERENCES `mascotas` (`id`)
            ON DELETE SET NULL ON UPDATE CASCADE,
          CONSTRAINT `fk_ventas_cita` FOREIGN KEY (`cita_id`) REFERENCES `citas` (`id`)
            ON DELETE SET NULL ON UPDATE CASCADE
        ) ENGINE=InnoDB
    """)

    # 8. VENTA_DETALLE (Sin columna derivada importe)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS `venta_detalle` (
          `id` INT(10) UNSIGNED NOT NULL AUTO_INCREMENT,
          `venta_id` INT(10) UNSIGNED NOT NULL,
          `catalogo_id` INT(10) UNSIGNED NOT NULL,
          `item_nombre` VARCHAR(150) NOT NULL,
          `cantidad` INT(10) UNSIGNED NOT NULL,
          `precio_unitario` DECIMAL(10,2) NOT NULL,
          `creado_en` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY (`id`),
          KEY `idx_detalle_venta` (`venta_id`),
          KEY `idx_detalle_catalogo` (`catalogo_id`),
          CONSTRAINT `fk_detalle_venta` FOREIGN KEY (`venta_id`) REFERENCES `ventas` (`id`)
            ON DELETE CASCADE ON UPDATE CASCADE,
          CONSTRAINT `fk_detalle_catalogo` FOREIGN KEY (`catalogo_id`) REFERENCES `catalogo` (`id`)
            ON DELETE RESTRICT ON UPDATE CASCADE
        ) ENGINE=InnoDB
    """)

    # VISTA SQL EN 3FN: Calcula subtotal, IVA, total y cambio dinámicamente
    cur.execute("""
        CREATE OR REPLACE VIEW `vw_ventas_totales` AS
        SELECT
          v.id,
          v.folio,
          v.fecha,
          v.usuario_id,
          v.cliente_id,
          v.mascota_id,
          v.cita_id,
          v.metodo_pago,
          ROUND(COALESCE(SUM(d.cantidad * d.precio_unitario), 0) / 1.16, 2) AS subtotal,
          ROUND(COALESCE(SUM(d.cantidad * d.precio_unitario), 0) - (COALESCE(SUM(d.cantidad * d.precio_unitario), 0) / 1.16), 2) AS iva,
          ROUND(COALESCE(SUM(d.cantidad * d.precio_unitario), 0), 2) AS total,
          v.recibido,
          ROUND(GREATEST(v.recibido - COALESCE(SUM(d.cantidad * d.precio_unitario), 0), 0), 2) AS cambio
        FROM ventas v
        LEFT JOIN venta_detalle d ON v.id = d.venta_id
        GROUP BY v.id
    """)

    # ==========================================================
    # SIEMBRA DE DATOS INICIALES
    # ==========================================================
    cur.execute("SELECT COUNT(*) FROM usuarios")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO usuarios (usuario, password, nombre, rol) VALUES (%s, %s, %s, %s)",
            [
                ('admin', '1234', 'Mostrador 01 (Admin)', 'Administrador'),
                ('vet', '1234', 'Dra. Sofía Ramírez', 'Veterinario'),
                ('caja', '1234', 'Luis Hernández', 'Caja'),
                ('inventario', '1234', 'Ana Morales', 'Inventario'),
            ]
        )

    cur.execute("SELECT COUNT(*) FROM categorias_catalogo")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO categorias_catalogo (id, nombre, tipo) VALUES (%s, %s, %s)",
            [
                (1, 'consulta', 'servicio'),
                (2, 'estetica', 'servicio'),
                (3, 'cirugia', 'servicio'),
                (4, 'laboratorio', 'servicio'),
                (5, 'alimento', 'producto'),
                (6, 'accesorio', 'producto'),
                (7, 'farmacia', 'producto'),
            ]
        )

    cur.execute("SELECT COUNT(*) FROM catalogo")
    if cur.fetchone()[0] == 0:
        cat_map = {
            'consulta': 1, 'estetica': 2, 'cirugia': 3, 'laboratorio': 4,
            'alimento': 5, 'accesorio': 6, 'farmacia': 7
        }
        items_raw = [
            # 35 SERVICIOS
            ('SRV-01', 'Consulta General Perro / Gato', 'consulta', 350.00, None, 30),
            ('SRV-02', 'Consulta de Urgencia Diurna', 'consulta', 550.00, None, 45),
            ('SRV-03', 'Consulta de Seguimiento / Revisión', 'consulta', 200.00, None, 20),
            ('SRV-04', 'Vacuna Polivalente Canina (Quíntuple)', 'consulta', 420.00, None, 20),
            ('SRV-05', 'Vacuna Antirrábica', 'consulta', 280.00, None, 15),
            ('SRV-06', 'Vacuna Triple Felina', 'consulta', 400.00, None, 20),
            ('SRV-07', 'Vacuna Leucemia Felina', 'consulta', 450.00, None, 20),
            ('SRV-08', 'Vacuna Bordetella (Tos de las Perreras)', 'consulta', 390.00, None, 15),
            ('SRV-09', 'Desparasitación Interna Oral', 'consulta', 180.00, None, 15),
            ('SRV-10', 'Certificado Médico de Viaje Nacional', 'consulta', 480.00, None, 30),
            ('SRV-11', 'Certificado Zoosanitario Internacional', 'consulta', 950.00, None, 45),
            ('SRV-12', 'Baño Básico Raza Pequeña', 'estetica', 260.00, None, 45),
            ('SRV-13', 'Baño Básico Raza Mediana', 'estetica', 340.00, None, 60),
            ('SRV-14', 'Baño Básico Raza Grande', 'estetica', 450.00, None, 75),
            ('SRV-15', 'Baño y Corte Estético Raza Pequeña', 'estetica', 380.00, None, 60),
            ('SRV-16', 'Baño y Corte Estético Raza Mediana', 'estetica', 480.00, None, 75),
            ('SRV-17', 'Baño y Corte Estético Raza Grande', 'estetica', 600.00, None, 90),
            ('SRV-18', 'Baño Medicado Dermatológico', 'estetica', 420.00, None, 60),
            ('SRV-19', 'Baño Antipulgas y Garrapatas', 'estetica', 360.00, None, 50),
            ('SRV-20', 'Corte de Uñas y Limpieza de Oídos', 'estetica', 120.00, None, 20),
            ('SRV-21', 'Limpieza Dental con Ultrasonido', 'cirugia', 1450.00, None, 60),
            ('SRV-22', 'Esterilización Felina (Macho)', 'cirugia', 1100.00, None, 45),
            ('SRV-23', 'Esterilización Felina (Hembra)', 'cirugia', 1500.00, None, 60),
            ('SRV-24', 'Esterilización Canina (Macho)', 'cirugia', 1650.00, None, 60),
            ('SRV-25', 'Esterilización Canina (Hembra)', 'cirugia', 2200.00, None, 90),
            ('SRV-26', 'Sutura de Herida Menor', 'cirugia', 750.00, None, 40),
            ('SRV-27', 'Biometría Hemática Completa', 'laboratorio', 380.00, None, 20),
            ('SRV-28', 'Química Sanguínea 6 Elementos', 'laboratorio', 520.00, None, 20),
            ('SRV-29', 'Química Sanguínea 12 Elementos', 'laboratorio', 850.00, None, 25),
            ('SRV-30', 'Examen General de Orina (EGO)', 'laboratorio', 260.00, None, 15),
            ('SRV-31', 'Coproparasitoscópico', 'laboratorio', 220.00, None, 15),
            ('SRV-32', 'Prueba Rápida Parvovirus / Moquillo', 'laboratorio', 490.00, None, 20),
            ('SRV-33', 'Prueba Rápida SIDA / Leucemia Felina', 'laboratorio', 540.00, None, 20),
            ('SRV-34', 'Ultrasonido Abdominal', 'laboratorio', 680.00, None, 30),
            ('SRV-35', 'Placa Radiográfica Digital (1 Toma)', 'laboratorio', 450.00, None, 20),
            # 60 ALIMENTOS
            ('ALI-01', 'Croquetas Premium Adulto 5kg', 'alimento', 650.00, 14, None),
            ('ALI-02', 'Alimento Húmedo Cachorro Sobre', 'alimento', 45.00, 4, None),
            ('ALI-03', 'Croquetas Cachorro Raza Pequeña 2kg', 'alimento', 320.00, 18, None),
            ('ALI-04', 'Croquetas Cachorro Raza Pequeña 4kg', 'alimento', 590.00, 12, None),
            ('ALI-05', 'Croquetas Cachorro Raza Mediana 10kg', 'alimento', 1180.00, 8, None),
            ('ALI-06', 'Croquetas Cachorro Raza Grande 15kg', 'alimento', 1620.00, 6, None),
            ('ALI-07', 'Croquetas Adulto Raza Pequeña 2kg', 'alimento', 295.00, 22, None),
            ('ALI-08', 'Croquetas Adulto Raza Pequeña 7.5kg', 'alimento', 940.00, 10, None),
            ('ALI-09', 'Croquetas Adulto Raza Mediana 15kg', 'alimento', 1490.00, 9, None),
            ('ALI-10', 'Croquetas Adulto Raza Grande 20kg', 'alimento', 1850.00, 7, None),
            ('ALI-11', 'Croquetas Senior +7 Años 3kg', 'alimento', 440.00, 11, None),
            ('ALI-12', 'Croquetas Senior +7 Años 12kg', 'alimento', 1390.00, 5, None),
            ('ALI-13', 'Croquetas Control de Peso Light 3kg', 'alimento', 460.00, 13, None),
            ('ALI-14', 'Croquetas Control de Peso Light 10kg', 'alimento', 1290.00, 6, None),
            ('ALI-15', 'Croquetas Piel Sensible Salmón 4kg', 'alimento', 680.00, 9, None),
            ('ALI-16', 'Croquetas Gastrointestinal Perro 2kg', 'alimento', 540.00, 8, None),
            ('ALI-17', 'Croquetas Renal Perro 3.5kg', 'alimento', 790.00, 5, None),
            ('ALI-18', 'Croquetas Hipoalergénico Perro 4kg', 'alimento', 920.00, 4, None),
            ('ALI-19', 'Lata Alimento Húmedo Pollo Perro 370g', 'alimento', 68.00, 25, None),
            ('ALI-20', 'Lata Alimento Húmedo Res Perro 370g', 'alimento', 68.00, 20, None),
            ('ALI-21', 'Lata Recuperación Convalecencia 156g', 'alimento', 89.00, 16, None),
            ('ALI-22', 'Sobre Alimento Adulto Cordero 100g', 'alimento', 24.00, 40, None),
            ('ALI-23', 'Sobre Alimento Adulto Pollo 100g', 'alimento', 24.00, 38, None),
            ('ALI-24', 'Croquetas Gato Gatito Kitten 1.5kg', 'alimento', 310.00, 15, None),
            ('ALI-25', 'Croquetas Gato Gatito Kitten 3kg', 'alimento', 570.00, 10, None),
            ('ALI-26', 'Croquetas Gato Adulto Salmón 1.5kg', 'alimento', 290.00, 19, None),
            ('ALI-27', 'Croquetas Gato Adulto Pollo 3kg', 'alimento', 520.00, 14, None),
            ('ALI-28', 'Croquetas Gato Adulto 7.5kg', 'alimento', 1120.00, 7, None),
            ('ALI-29', 'Croquetas Gato Esterilizado 2kg', 'alimento', 430.00, 12, None),
            ('ALI-30', 'Croquetas Gato Control Bolas de Pelo 2kg', 'alimento', 450.00, 11, None),
            ('ALI-31', 'Croquetas Gato Urinario Care 1.8kg', 'alimento', 560.00, 8, None),
            ('ALI-32', 'Croquetas Gato Renal 2kg', 'alimento', 610.00, 6, None),
            ('ALI-33', 'Sobre Gato Atún en Salsa 85g', 'alimento', 22.00, 50, None),
            ('ALI-34', 'Sobre Gato Salmón en Gelatina 85g', 'alimento', 22.00, 45, None),
            ('ALI-35', 'Sobre Gato Pollo y Pavito 85g', 'alimento', 22.00, 42, None),
            ('ALI-36', 'Lata Paté Gourmet Gato 156g', 'alimento', 48.00, 24, None),
            ('ALI-37', 'Premios Dentales Perro Chico 7 pzas', 'alimento', 85.00, 18, None),
            ('ALI-38', 'Premios Dentales Perro Mediano 7 pzas', 'alimento', 115.00, 15, None),
            ('ALI-39', 'Premios Dentales Perro Grande 7 pzas', 'alimento', 145.00, 12, None),
            ('ALI-40', 'Galletas Horneadas Mantequilla Maní 300g', 'alimento', 95.00, 20, None),
            ('ALI-41', 'Tiras de Pechuga de Pollo Deshidratada 150g', 'alimento', 135.00, 16, None),
            ('ALI-42', 'Hueso Carnaza Natural Mediano', 'alimento', 55.00, 25, None),
            ('ALI-43', 'Hueso Carnaza Trenzado Grande', 'alimento', 90.00, 14, None),
            ('ALI-44', 'Premios Cremosos Gato Atún 4 tubos', 'alimento', 78.00, 30, None),
            ('ALI-45', 'Premios Cremosos Gato Salmón 4 tubos', 'alimento', 78.00, 28, None),
            ('ALI-46', 'Bocaditos Crujientes Gato Catnip 60g', 'alimento', 52.00, 22, None),
            ('ALI-47', 'Leche Maternizada Cachorro Polvo 300g', 'alimento', 340.00, 7, None),
            ('ALI-48', 'Leche Maternizada Gatito Polvo 250g', 'alimento', 320.00, 6, None),
            ('ALI-49', 'Alimento para Conejo Adulto Pellets 2kg', 'alimento', 165.00, 10, None),
            ('ALI-50', 'Heno Timothy Natural para Roedores 1kg', 'alimento', 190.00, 9, None),
            ('ALI-51', 'Semillas Mixtas para Periquito y Canario 1kg', 'alimento', 75.00, 15, None),
            ('ALI-52', 'Alimento para Tortuga Acuática Sticks 250g', 'alimento', 110.00, 12, None),
            ('ALI-53', 'Alimento Hámster y Jerbo Mix 500g', 'alimento', 85.00, 14, None),
            ('ALI-54', 'Croquetas Cordero y Arroz 8kg', 'alimento', 980.00, 8, None),
            ('ALI-55', 'Croquetas Energía Alto Rendimiento 15kg', 'alimento', 1550.00, 5, None),
            ('ALI-56', 'Premios Entrenamiento Mini Hígado 100g', 'alimento', 72.00, 24, None),
            ('ALI-57', 'Sazonador Caldo de Huesos Perro 250ml', 'alimento', 120.00, 11, None),
            ('ALI-58', 'Malta Anti-Bolas de Pelo Gato 100g', 'alimento', 165.00, 9, None),
            ('ALI-59', 'Croquetas Gato Interior Indoor 3kg', 'alimento', 540.00, 10, None),
            ('ALI-60', 'Croquetas Cachorro Raza Gigante 15kg', 'alimento', 1690.00, 4, None),
            # 65 ACCESORIOS
            ('ACC-01', 'Collar de Nylon Ajustable Chico Rojo', 'accesorio', 95.00, 20, None),
            ('ACC-02', 'Collar de Nylon Ajustable Mediano Azul', 'accesorio', 120.00, 18, None),
            ('ACC-03', 'Collar de Nylon Ajustable Grande Negro', 'accesorio', 145.00, 15, None),
            ('ACC-04', 'Pechera Arnés Antitirones Chica', 'accesorio', 260.00, 12, None),
            ('ACC-05', 'Pechera Arnés Antitirones Mediana', 'accesorio', 310.00, 14, None),
            ('ACC-06', 'Pechera Arnés Antitirones Grande', 'accesorio', 360.00, 10, None),
            ('ACC-07', 'Correa Plana Reflejante 1.5m', 'accesorio', 160.00, 22, None),
            ('ACC-08', 'Correa Retráctil Cinta 5m hasta 25kg', 'accesorio', 340.00, 9, None),
            ('ACC-09', 'Collar Gato con Cascabel y Broche Seguridad', 'accesorio', 85.00, 25, None),
            ('ACC-10', 'Arnés y Correa Paseador para Gato', 'accesorio', 195.00, 11, None),
            ('ACC-11', 'Plato Acero Inoxidable Antideslizante Chico', 'accesorio', 90.00, 20, None),
            ('ACC-12', 'Plato Acero Inoxidable Antideslizante Mediano', 'accesorio', 125.00, 18, None),
            ('ACC-13', 'Plato Acero Inoxidable Antideslizante Grande', 'accesorio', 160.00, 14, None),
            ('ACC-14', 'Comedero Lento Anti-Ansiedad Espiral', 'accesorio', 210.00, 12, None),
            ('ACC-15', 'Bebedero Fuente Automática 2L', 'accesorio', 580.00, 6, None),
            ('ACC-16', 'Bebedero Portátil Botella de Viaje 500ml', 'accesorio', 175.00, 15, None),
            ('ACC-17', 'Cama Ortopédica Acolchada Chica', 'accesorio', 420.00, 8, None),
            ('ACC-18', 'Cama Ortopédica Acolchada Mediana', 'accesorio', 590.00, 7, None),
            ('ACC-19', 'Cama Ortopédica Acolchada Grande', 'accesorio', 780.00, 5, None),
            ('ACC-20', 'Cama Iglú Cueva para Gato', 'accesorio', 460.00, 9, None),
            ('ACC-21', 'Transportadora Rígida Avión Chica', 'accesorio', 650.00, 6, None),
            ('ACC-22', 'Transportadora Rígida Avión Mediana', 'accesorio', 890.00, 4, None),
            ('ACC-23', 'Mochila Transportadora Burbuja Gato', 'accesorio', 620.00, 7, None),
            ('ACC-24', 'Arenero Cerrado con Filtro y Pala', 'accesorio', 490.00, 8, None),
            ('ACC-25', 'Arenero Abierto Borde Alto', 'accesorio', 220.00, 12, None),
            ('ACC-26', 'Arena Sanitaria Aglutinante 5kg', 'accesorio', 145.00, 24, None),
            ('ACC-27', 'Arena Sanitaria Aglutinante 10kg', 'accesorio', 260.00, 16, None),
            ('ACC-28', 'Arena Sílica Cristal 3.8L', 'accesorio', 210.00, 10, None),
            ('ACC-29', 'Pala Recolectora de Arena Reforzada', 'accesorio', 55.00, 20, None),
            ('ACC-30', 'Tapetes Entrenadores Absorbentes 30 pzas', 'accesorio', 240.00, 15, None),
            ('ACC-31', 'Rollo Bolsas Biodegradables Heces 8 rollos', 'accesorio', 95.00, 30, None),
            ('ACC-32', 'Dispensador Huesito con Rollo Bolsas', 'accesorio', 45.00, 25, None),
            ('ACC-33', 'Pelota Caucho Macizo Rebote Alto', 'accesorio', 85.00, 22, None),
            ('ACC-34', 'Juguete Dispensador de Premios Caucho', 'accesorio', 195.00, 14, None),
            ('ACC-35', 'Cuerda Dental Trenzada 2 Nudos', 'accesorio', 90.00, 18, None),
            ('ACC-36', 'Peluche Chiflador Diseño Pato', 'accesorio', 135.00, 16, None),
            ('ACC-37', 'Frisbee Flexible de Silicón', 'accesorio', 120.00, 15, None),
            ('ACC-38', 'Vara Interactiva Plumas para Gato', 'accesorio', 75.00, 24, None),
            ('ACC-39', 'Pack 3 Ratones con Hierba Gatera', 'accesorio', 68.00, 26, None),
            ('ACC-40', 'Torre Rascador de Sisal con Pelota', 'accesorio', 480.00, 6, None),
            ('ACC-41', 'Tapete Rascador Cartón Corrugado', 'accesorio', 130.00, 14, None),
            ('ACC-42', 'Túnel Plegable de Juego para Gato', 'accesorio', 230.00, 9, None),
            ('ACC-43', 'Cepillo Carda Autolimpiable Pelo Largo', 'accesorio', 185.00, 14, None),
            ('ACC-44', 'Guante Masajeador Quitapelo', 'accesorio', 95.00, 18, None),
            ('ACC-45', 'Cortaúñas Tipo Guillotina con Tope', 'accesorio', 130.00, 15, None),
            ('ACC-46', 'Shampoo Avena y Aloe Vera 500ml', 'accesorio', 165.00, 16, None),
            ('ACC-47', 'Shampoo Antipulgas y Garrapatas 500ml', 'accesorio', 180.00, 14, None),
            ('ACC-48', 'Shampoo Pelo Blanco Abrillantador 500ml', 'accesorio', 175.00, 10, None),
            ('ACC-49', 'Toallitas Húmedas Limpiadoras 80 pzas', 'accesorio', 98.00, 20, None),
            ('ACC-50', 'Colonia Desodorante Frescura Herbal 120ml', 'accesorio', 115.00, 15, None),
            ('ACC-51', 'Cepillo Dental Dedal y Pasta Enzimática', 'accesorio', 155.00, 13, None),
            ('ACC-52', 'Collar Isabelino Plástico #10 (Chico)', 'accesorio', 95.00, 12, None),
            ('ACC-53', 'Collar Isabelino Plástico #15 (Mediano)', 'accesorio', 125.00, 10, None),
            ('ACC-54', 'Collar Isabelino Plástico #20 (Grande)', 'accesorio', 155.00, 8, None),
            ('ACC-55', 'Suéter Tejido Invierno Talla Chica', 'accesorio', 210.00, 10, None),
            ('ACC-56', 'Suéter Tejido Invierno Talla Mediana', 'accesorio', 250.00, 9, None),
            ('ACC-57', 'Impermeable con Capucha Talla Mediana', 'accesorio', 290.00, 7, None),
            ('ACC-58', 'Placa Identificadora Huesito Grabable', 'accesorio', 70.00, 25, None),
            ('ACC-59', 'Cinturón de Seguridad Auto para Mascota', 'accesorio', 135.00, 14, None),
            ('ACC-60', 'Cubierta Protectora Asiento Trasero Auto', 'accesorio', 450.00, 6, None),
            ('ACC-61', 'Jaula Plegable Metálica 76cm', 'accesorio', 1150.00, 4, None),
            ('ACC-62', 'Feliway Difusor Feromonas Calma Gato', 'accesorio', 690.00, 7, None),
            ('ACC-63', 'Adaptil Collar Feromonas Calma Perro', 'accesorio', 640.00, 6, None),
            ('ACC-64', 'Bozal Canasta Silicón Mediano', 'accesorio', 220.00, 8, None),
            ('ACC-65', 'Bozal Canasta Silicón Grande', 'accesorio', 260.00, 7, None),
            # 46 FARMACIA
            ('FAR-01', 'Tableta Antipulgas 1 Mes Perro 4-10kg', 'farmacia', 340.00, 18, None),
            ('FAR-02', 'Tableta Antipulgas 1 Mes Perro 10-20kg', 'farmacia', 390.00, 16, None),
            ('FAR-03', 'Tableta Antipulgas 1 Mes Perro 20-40kg', 'farmacia', 450.00, 14, None),
            ('FAR-04', 'Tableta Antipulgas 3 Meses Perro 4.5-10kg', 'farmacia', 680.00, 12, None),
            ('FAR-05', 'Tableta Antipulgas 3 Meses Perro 10-20kg', 'farmacia', 760.00, 11, None),
            ('FAR-06', 'Tableta Antipulgas 3 Meses Perro 20-40kg', 'farmacia', 860.00, 9, None),
            ('FAR-07', 'Pipeta Antipulgas y Parásitos Gato 2.5-7.5kg', 'farmacia', 320.00, 20, None),
            ('FAR-08', 'Pipeta Antipulgas Perro Chico hasta 10kg', 'farmacia', 240.00, 18, None),
            ('FAR-09', 'Pipeta Antipulgas Perro Mediano 10-25kg', 'farmacia', 280.00, 15, None),
            ('FAR-10', 'Collar Antipulgas 8 Meses Perro Chico', 'farmacia', 690.00, 8, None),
            ('FAR-11', 'Collar Antipulgas 8 Meses Perro Grande', 'farmacia', 780.00, 7, None),
            ('FAR-12', 'Desparasitante Amplio Espectro Perro 10kg (2 tabs)', 'farmacia', 165.00, 25, None),
            ('FAR-13', 'Desparasitante Amplio Espectro Perro 35kg (2 tabs)', 'farmacia', 260.00, 15, None),
            ('FAR-14', 'Desparasitante Suspensión Cachorro 20ml', 'farmacia', 140.00, 16, None),
            ('FAR-15', 'Desparasitante Gato Amplio Espectro (2 tabs)', 'farmacia', 180.00, 22, None),
            ('FAR-16', 'Amoxicilina + Ácido Clavulánico 250mg (10 tabs)', 'farmacia', 290.00, 14, None),
            ('FAR-17', 'Amoxicilina + Ácido Clavulánico 500mg (10 tabs)', 'farmacia', 410.00, 12, None),
            ('FAR-18', 'Enrofloxacina 50mg (20 tabletas)', 'farmacia', 240.00, 15, None),
            ('FAR-19', 'Doxiciclina 100mg (20 tabletas)', 'farmacia', 270.00, 13, None),
            ('FAR-20', 'Cefalexina 300mg (14 tabletas)', 'farmacia', 310.00, 11, None),
            ('FAR-21', 'Metronidazol Suspensión Oral 60ml', 'farmacia', 185.00, 14, None),
            ('FAR-22', 'Meloxicam 1mg Antiinflamatorio (10 tabs)', 'farmacia', 210.00, 18, None),
            ('FAR-23', 'Meloxicam 2.5mg Antiinflamatorio (10 tabs)', 'farmacia', 280.00, 15, None),
            ('FAR-24', 'Carprofeno 75mg Analgésico (14 tabs)', 'farmacia', 390.00, 10, None),
            ('FAR-25', 'Prednisolona 5mg (20 tabletas)', 'farmacia', 175.00, 16, None),
            ('FAR-26', 'Oclacitinib Dermatitis Alérgica 5.4mg (20 tabs)', 'farmacia', 1150.00, 6, None),
            ('FAR-27', 'Gotas Óticas Antibiótico y Antimicótico 15ml', 'farmacia', 245.00, 14, None),
            ('FAR-28', 'Limpiador Ótico Suave Mantenimiento 100ml', 'farmacia', 195.00, 16, None),
            ('FAR-29', 'Gotas Oftálmicas Tobramicina 5ml', 'farmacia', 220.00, 13, None),
            ('FAR-30', 'Lágrimas Artificiales Lubricante Ocular 10ml', 'farmacia', 185.00, 15, None),
            ('FAR-31', 'Pomada Cicatrizante y Antiséptica 30g', 'farmacia', 160.00, 20, None),
            ('FAR-32', 'Spray Antiséptico Clorhexidina 120ml', 'farmacia', 175.00, 18, None),
            ('FAR-33', 'Shampoo Medicado Clorhexidina y Miconazol 250ml', 'farmacia', 320.00, 12, None),
            ('FAR-34', 'Probióticos Gastrointestinales Sobres (15 pzas)', 'farmacia', 380.00, 14, None),
            ('FAR-35', 'Pasta Protectora Gástrica Caolín y Pectina 30ml', 'farmacia', 260.00, 11, None),
            ('FAR-36', 'Condroprotector Glucosamina y Condroitina (30 tabs)', 'farmacia', 490.00, 10, None),
            ('FAR-37', 'Suplemento Omega 3 y 6 Piel y Pelaje 60 cáps', 'farmacia', 340.00, 13, None),
            ('FAR-38', 'Multivitamínico y Minerales Perro (60 tabs)', 'farmacia', 290.00, 15, None),
            ('FAR-39', 'Gel Energético Nutricional Alta Calorías 120g', 'farmacia', 250.00, 9, None),
            ('FAR-40', 'Protector Hepático Silimarina (30 tabs)', 'farmacia', 420.00, 10, None),
            ('FAR-41', 'Suero Oral Rehidratante Electrolitos 500ml', 'farmacia', 65.00, 24, None),
            ('FAR-42', 'Gasas Estériles Caja 10 Sobres', 'farmacia', 55.00, 30, None),
            ('FAR-43', 'Venda Elástica Cohesiva Veterinaria 5cm', 'farmacia', 48.00, 28, None),
            ('FAR-44', 'Jeringa 3ml con Aguja (Paquete 10 pzas)', 'farmacia', 45.00, 25, None),
            ('FAR-45', 'Lisina en Gel Inmunológico Gato 50ml', 'farmacia', 310.00, 11, None),
            ('FAR-46', 'Suplemento Urinario Arándano Gato (30 masticables)', 'farmacia', 350.00, 9, None),
        ]
        rows_catalogo = [
            (cat_map[cat], cod, nom, pre, stk, dur)
            for cod, nom, cat, pre, stk, dur in items_raw
        ]
        cur.executemany(
            """INSERT INTO catalogo (categoria_id, codigo, nombre, precio, stock, duracion_min)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            rows_catalogo
        )

    cur.execute("SELECT COUNT(*) FROM clientes")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO clientes (id, nombre, telefono, email, direccion) VALUES (%s, %s, %s, %s, %s)",
            [
                (1, 'Público General', '0000000000', None, 'Mostrador'),
                (2, 'Carlos Mendoza', '7711234567', 'carlos.mendoza@email.com', 'Col. Centro, Pachuca'),
                (3, 'Mariana López', '7719876543', 'mariana.lopez@email.com', 'Blvd. Colosio, Pachuca'),
                (4, 'Roberto Gómez', '7714567890', 'roberto.gomez@email.com', 'Zona Plateada, Pachuca'),
            ]
        )

    cur.execute("SELECT COUNT(*) FROM mascotas")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO mascotas (id, cliente_id, nombre, especie, raza, sexo, peso_kg) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            [
                (1, 2, 'Max', 'perro', 'Golden Retriever', 'macho', 28.50),
                (2, 3, 'Luna', 'gato', 'Siamés', 'hembra', 4.10),
                (3, 4, 'Rocky', 'perro', 'Bulldog Francés', 'macho', 12.80),
            ]
        )

    cur.execute("SELECT COUNT(*) FROM citas")
    if cur.fetchone()[0] == 0:
        cur.execute("""
            INSERT INTO citas (mascota_id, servicio_id, veterinario_id, fecha_hora, motivo_clinico, diagnostico_notas, estado)
            VALUES (1, 4, 2, CONCAT(CURDATE(), ' 11:00:00'), 'Refuerzo de vacuna anual y revisión general', 'Paciente sano, sin fiebre', 'pendiente')
        """)

    conn.commit()
    cur.close()
    conn.close()

@app.route('/')
def index():
    return render_template('index.html')

# ==========================================
# 1. AUTENTICACIÓN / LOGIN
# ==========================================
@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json() or {}
    usuario = data.get('usuario', '').strip()
    password = data.get('password', '').strip()

    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT id, usuario, nombre, rol
           FROM usuarios
           WHERE usuario = %s AND password = %s AND activo = 1""",
        (usuario, password)
    )
    user = cur.fetchone()
    cur.close()
    conn.close()

    if user:
        return jsonify({'usuario': user}), 200
    return jsonify({'mensaje': 'Usuario o contraseña incorrectos'}), 401

# ==========================================
# 2. CATÁLOGO (JOIN 3FN con categorias_catalogo)
# ==========================================
@app.route('/api/catalogo', methods=['GET'])
def get_catalogo():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT
            c.id,
            c.codigo,
            c.nombre,
            cc.tipo,
            cc.nombre AS categoria,
            c.precio,
            c.stock,
            c.duracion_min
        FROM catalogo c
        INNER JOIN categorias_catalogo cc ON c.categoria_id = cc.id
        WHERE c.activo = 1
        ORDER BY c.id ASC
    """)
    rows = cur.fetchall()
    for r in rows:
        r['precio'] = float(r['precio'])
    cur.close()
    conn.close()
    return jsonify(rows)

@app.route('/api/catalogo', methods=['POST'])
def add_catalogo():
    data = request.get_json() or {}
    categoria = data['categoria'].strip().lower()

    conn = get_db()
    cur = conn.cursor()

    cur.execute("SELECT id, tipo FROM categorias_catalogo WHERE nombre = %s", (categoria,))
    cat_row = cur.fetchone()
    if not cat_row:
        cur.close()
        conn.close()
        return jsonify({'mensaje': 'Categoría no válida'}), 400

    categoria_id, tipo = cat_row
    prefijo = 'SRV' if tipo == 'servicio' else categoria[:3].upper()

    cur.execute("SELECT COUNT(*) FROM catalogo")
    siguiente = cur.fetchone()[0] + 1
    codigo = f"{prefijo}-{siguiente:03d}"

    stock = int(data['stock']) if tipo == 'producto' and data.get('stock') is not None else None
    duracion_min = int(data['duracion_min']) if tipo == 'servicio' and data.get('duracion_min') is not None else None

    cur.execute("""
        INSERT INTO catalogo (categoria_id, codigo, nombre, precio, stock, duracion_min, activo)
        VALUES (%s, %s, %s, %s, %s, %s, 1)
    """, (
        categoria_id,
        codigo,
        data['nombre'].strip(),
        float(data['precio']),
        stock,
        duracion_min
    ))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({'mensaje': 'Artículo registrado correctamente', 'codigo': codigo}), 201

@app.route('/api/catalogo/<int:item_id>/restock', methods=['PUT'])
def restock_catalogo(item_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        UPDATE catalogo c
        INNER JOIN categorias_catalogo cc ON c.categoria_id = cc.id
        SET c.stock = COALESCE(c.stock, 0) + 5
        WHERE c.id = %s AND cc.tipo = 'producto'
    """, (item_id,))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({'mensaje': 'Stock incrementado +5 unidades'})

# ==========================================
# 3. CLIENTES, MASCOTAS Y VETERINARIOS
# ==========================================
@app.route('/api/clientes', methods=['GET'])
def get_clientes():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT id, nombre, telefono, email, direccion
        FROM clientes
        WHERE id > 1
        ORDER BY nombre ASC
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify(rows)

@app.route('/api/mascotas', methods=['GET'])
def get_mascotas():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT
            m.id,
            m.cliente_id,
            m.nombre,
            m.especie,
            m.raza,
            m.sexo,
            m.fecha_nacimiento,
            m.peso_kg,
            c.nombre AS propietario,
            c.telefono,
            (
                SELECT ci.motivo_clinico
                FROM citas ci
                WHERE ci.mascota_id = m.id
                ORDER BY ci.fecha_hora DESC, ci.id DESC
                LIMIT 1
            ) AS ultimo_motivo
        FROM mascotas m
        INNER JOIN clientes c ON m.cliente_id = c.id
        ORDER BY m.id DESC
    """)
    rows = cur.fetchall()
    for r in rows:
        if r['peso_kg'] is not None:
            r['peso_kg'] = float(r['peso_kg'])
        if r['fecha_nacimiento'] is not None:
            r['fecha_nacimiento'] = str(r['fecha_nacimiento'])
    cur.close()
    conn.close()
    return jsonify(rows)

@app.route('/api/mascotas', methods=['POST'])
def add_mascota():
    data = request.get_json() or {}
    conn = get_db()
    cur = conn.cursor()

    try:
        cliente_id = data.get('cliente_id')
        if not cliente_id:
            cur.execute(
                "INSERT INTO clientes (nombre, telefono) VALUES (%s, %s)",
                (data['propietario'].strip(), data['telefono'].strip())
            )
            cliente_id = cur.lastrowid

        peso_kg = float(data['peso_kg']) if data.get('peso_kg') else None
        fecha_nac = data.get('fecha_nacimiento') or None

        cur.execute("""
            INSERT INTO mascotas (cliente_id, nombre, especie, raza, sexo, fecha_nacimiento, peso_kg)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (
            cliente_id,
            data['nombre'].strip(),
            data['especie'],
            (data.get('raza') or '').strip() or None,
            data.get('sexo', 'desconocido'),
            fecha_nac,
            peso_kg
        ))
        mascota_id = cur.lastrowid

        motivo = (data.get('motivo_clinico') or '').strip()
        if motivo:
            cur.execute("""
                SELECT c.id FROM catalogo c
                INNER JOIN categorias_catalogo cc ON c.categoria_id = cc.id
                WHERE cc.tipo = 'servicio' AND c.activo = 1
                ORDER BY c.id ASC LIMIT 1
            """)
            srv = cur.fetchone()
            cur.execute("SELECT id FROM usuarios WHERE rol = 'Veterinario' AND activo = 1 ORDER BY id ASC LIMIT 1")
            vet = cur.fetchone()
            if srv and vet:
                cur.execute("""
                    INSERT INTO citas (mascota_id, servicio_id, veterinario_id, fecha_hora, motivo_clinico, estado)
                    VALUES (%s, %s, %s, NOW(), %s, 'pendiente')
                """, (mascota_id, srv[0], vet[0], motivo))

        conn.commit()
        return jsonify({'mensaje': 'Mascota registrada correctamente', 'id': mascota_id}), 201
    except Exception as e:
        conn.rollback()
        return jsonify({'mensaje': str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route('/api/veterinarios', methods=['GET'])
def get_veterinarios():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, nombre FROM usuarios WHERE rol = 'Veterinario' AND activo = 1 ORDER BY nombre ASC")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify(rows)

# ==========================================
# 4. CITAS Y EXPEDIENTE CLÍNICO
# ==========================================
@app.route('/api/citas', methods=['GET'])
def get_citas():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT
            ci.id,
            ci.mascota_id,
            ci.servicio_id,
            ci.veterinario_id,
            DATE_FORMAT(ci.fecha_hora, '%Y-%m-%d %H:%i') AS fecha_hora,
            ci.motivo_clinico,
            ci.diagnostico_notas,
            ci.estado,
            m.nombre AS mascota,
            m.especie,
            m.raza,
            cl.nombre AS propietario,
            u.nombre AS veterinario,
            ca.nombre AS servicio,
            ca.precio
        FROM citas ci
        INNER JOIN mascotas m ON ci.mascota_id = m.id
        INNER JOIN clientes cl ON m.cliente_id = cl.id
        INNER JOIN usuarios u ON ci.veterinario_id = u.id
        INNER JOIN catalogo ca ON ci.servicio_id = ca.id
        ORDER BY ci.fecha_hora DESC, ci.id DESC
    """)
    rows = cur.fetchall()
    for r in rows:
        r['precio'] = float(r['precio'])
    cur.close()
    conn.close()
    return jsonify(rows)

@app.route('/api/citas', methods=['POST'])
def add_cita():
    data = request.get_json() or {}
    fecha_hora = f"{data['fecha']} {data['hora']}:00"
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO citas (mascota_id, servicio_id, veterinario_id, fecha_hora, motivo_clinico, diagnostico_notas, estado)
        VALUES (%s, %s, %s, %s, %s, %s, 'pendiente')
    """, (
        data['mascota_id'],
        data['servicio_id'],
        data['veterinario_id'],
        fecha_hora,
        data['motivo_clinico'].strip(),
        (data.get('diagnostico_notas') or '').strip() or None
    ))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({'mensaje': 'Cita agendada correctamente'}), 201

@app.route('/api/citas/<int:cita_id>/diagnostico', methods=['PUT'])
def update_diagnostico(cita_id):
    data = request.get_json() or {}
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        UPDATE citas
        SET diagnostico_notas = %s,
            estado = COALESCE(%s, estado)
        WHERE id = %s
    """, (
        (data.get('diagnostico_notas') or '').strip() or None,
        data.get('estado'),
        cita_id
    ))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({'mensaje': 'Diagnóstico clínico guardado'})

# ==========================================
# 5. VENTAS EN 3FN ESTRICTA (Usando vista vw_ventas_totales)
# ==========================================
@app.route('/api/ventas', methods=['GET'])
def get_ventas():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT
            v.id,
            v.folio,
            DATE_FORMAT(v.fecha, '%Y-%m-%d %H:%i') AS fecha,
            v.metodo_pago,
            v.subtotal,
            v.iva,
            v.total,
            v.recibido,
            v.cambio,
            u.nombre AS cajero,
            u.rol,
            cl.nombre AS cliente,
            COALESCE(m.nombre, 'N/A') AS mascota
        FROM vw_ventas_totales v
        INNER JOIN usuarios u ON v.usuario_id = u.id
        INNER JOIN clientes cl ON v.cliente_id = cl.id
        LEFT JOIN mascotas m ON v.mascota_id = m.id
        ORDER BY v.id DESC
    """)
    ventas = cur.fetchall()

    for v in ventas:
        v['subtotal'] = float(v['subtotal'])
        v['iva'] = float(v['iva'])
        v['total'] = float(v['total'])
        v['recibido'] = float(v['recibido'])
        v['cambio'] = float(v['cambio'])

        cur.execute("""
            SELECT
                item_nombre,
                cantidad,
                precio_unitario,
                ROUND(cantidad * precio_unitario, 2) AS importe
            FROM venta_detalle
            WHERE venta_id = %s
            ORDER BY id ASC
        """, (v['id'],))
        items = cur.fetchall()
        for it in items:
            it['precio_unitario'] = float(it['precio_unitario'])
            it['importe'] = float(it['importe'])
        v['items'] = items

    cur.close()
    conn.close()
    return jsonify(ventas)

@app.route('/api/ventas', methods=['POST'])
def create_venta():
    data = request.get_json() or {}
    items = data.get('items', [])
    if not items:
        return jsonify({'mensaje': 'El ticket no contiene artículos'}), 400

    conn = get_db()
    cur = conn.cursor()

    try:
        # Solo Caja o Administrador pueden cobrar (Veterinario bloqueado)
        cur.execute("SELECT rol FROM usuarios WHERE id = %s AND activo = 1", (data.get('usuario_id'),))
        row_user = cur.fetchone()
        if not row_user or row_user[0] not in ('Caja', 'Administrador'):
            return jsonify({'mensaje': 'Acceso denegado: solo el rol de Caja o Administrador puede realizar cobros.'}), 403

        mascota_id = data.get('mascota_id') or None
        cliente_id = data.get('cliente_id') or 1  # ID 1 = Público General

        # Consistencia 3FN: si hay mascota, el cliente_id siempre corresponde al dueño real de esa mascota
        if mascota_id:
            cur.execute("SELECT cliente_id FROM mascotas WHERE id = %s", (mascota_id,))
            row_cli = cur.fetchone()
            if row_cli:
                cliente_id = row_cli[0]

        folio = f"VC-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        fecha_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        cur.execute("""
            INSERT INTO ventas (
                folio, fecha, usuario_id, cliente_id, mascota_id, cita_id, metodo_pago, recibido
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            folio,
            fecha_str,
            data['usuario_id'],
            cliente_id,
            mascota_id,
            data.get('cita_id') or None,
            data['metodo_pago'],
            float(data['recibido'])
        ))
        venta_id = cur.lastrowid

        for item in items:
            qty = int(item['qty'])
            precio = float(item['precio'])

            cur.execute("""
                INSERT INTO venta_detalle (venta_id, catalogo_id, item_nombre, cantidad, precio_unitario)
                VALUES (%s, %s, %s, %s, %s)
            """, (venta_id, item['id'], item['nombre'], qty, precio))

            cur.execute("""
                UPDATE catalogo c
                INNER JOIN categorias_catalogo cc ON c.categoria_id = cc.id
                SET c.stock = GREATEST(c.stock - %s, 0)
                WHERE c.id = %s AND cc.tipo = 'producto'
            """, (qty, item['id']))

        if data.get('cita_id'):
            cur.execute("UPDATE citas SET estado = 'completada' WHERE id = %s", (data['cita_id'],))

        conn.commit()
        return jsonify({'folio': folio, 'fecha': fecha_str}), 201

    except Exception as e:
        conn.rollback()
        return jsonify({'mensaje': str(e)}), 500
    finally:
        cur.close()
        conn.close()

if __name__ == '__main__':
    init_db()
    app.run(debug=True)