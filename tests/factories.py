from services.personal_service import PersonalData


def familiar(ncal="1006777", apellidos="BERENGUEL JURADO", nombres="FERNANDO GABRIEL",
             titular_apellidos="CONTRERAS EGÚSQUIZA", titular_nombres="CARMEN ESPERANZA",
             parentesco="CÓNYUGE", caducidad="2028-10-22", impreso=False, foto=None) -> PersonalData:
    return PersonalData(ncal, apellidos, nombres, titular_apellidos, titular_nombres,
                        parentesco, caducidad, impreso=impreso, foto=foto)


def raw(**overrides) -> dict:
    """Datos tal como llegan del formulario (sin normalizar)."""
    values = {"ncal": "1006777", "apellidos": "berenguel  jurado", "nombres": " fernando gabriel",
              "titular_apellidos": "Contreras Egúsquiza", "titular_nombres": "Carmen Esperanza",
              "parentesco": "cónyuge", "caducidad": "22/10/2028"}
    values.update(overrides)
    return values
