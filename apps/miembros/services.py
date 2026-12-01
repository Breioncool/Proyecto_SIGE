import qrcode

def generar_qr_miembro(miembro_uuid):
    """
    Genera un código QR que codifica estrictamente el UUID del miembro 
    en texto plano. No contiene enlaces ni datos personales.
    Retorna un objeto imagen (PIL).
    """
    # Convertimos el UUID a string para asegurarnos
    texto_qr = str(miembro_uuid)
    
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(texto_qr)
    qr.make(fit=True)
    
    imagen = qr.make_image(fill_color="black", back_color="white")
    return imagen
