import unittest
from io import BytesIO

from PIL import Image, ImageChops

from models.constants import (FRONT_TEMPLATE_PATH, PHOTO_BOX, RENDER_SCALE, TEXT_MAX_X,
                              TEXT_STYLES, TEMPLATE_SIZE)
from services.carnet_service import CarnetService
from services.personal_service import PersonalService
from tests.factories import familiar

S = RENDER_SCALE


def text_area(key, line):
    style = TEXT_STYLES[key]
    baseline = style.baselines[line]
    return (style.x * S - 2, round((baseline - 17) * S), TEXT_MAX_X * S, round((baseline + 4) * S))


AREAS = [text_area(key, line) for key, style in TEXT_STYLES.items() for line in range(len(style.baselines))]
PHOTO_AREA = tuple(v * S for v in PHOTO_BOX)


def photo_bytes(color="red", size=(300, 400)):
    output = BytesIO()
    Image.new("RGB", size, color).save(output, format="JPEG")
    return output.getvalue()


class CarnetServiceTest(unittest.TestCase):
    def setUp(self):
        with Image.open(FRONT_TEMPLATE_PATH) as template:
            self.assertEqual(template.size, TEMPLATE_SIZE)
            self.template = template.convert("RGB").resize(
                (template.width * S, template.height * S), Image.Resampling.LANCZOS)
        self.service = CarnetService()

    def changed(self, carnet, area):
        return ImageChops.difference(carnet.convert("RGB").crop(area), self.template.crop(area)).getbbox()

    def test_draws_every_field_and_photo_only_in_their_areas(self):
        long_data = familiar(apellidos="FERNÁNDEZ-CASTAÑEDA VILLANUEVA RODRÍGUEZ DEL CARPIO",
                             nombres="MARÍA DE LOS ÁNGELES GUADALUPE DEL ROSARIO",
                             titular_apellidos="DE LA TORRE UGARTE Y VILLAVICENCIO MONTOYA",
                             parentesco="CONVIVIENTE RECONOCIDO JUDICIALMENTE")
        for data in (familiar(foto=photo_bytes()), long_data):
            with self.subTest(apellidos=data.apellidos):
                carnet = self.service.generar_carnet(data)
                self.assertEqual(carnet.size, self.template.size)
                for area in AREAS:
                    self.assertIsNotNone(self.changed(carnet, area), area)
                outside = carnet.convert("RGB")
                areas = AREAS + ([PHOTO_AREA] if data.foto else [])
                for area in areas:
                    outside.paste(self.template.crop(area), area[:2])
                self.assertIsNone(ImageChops.difference(outside, self.template).getbbox())

    def test_photo_fills_the_box_and_is_optional(self):
        carnet = self.service.generar_carnet(familiar(foto=photo_bytes("red", (1000, 200))))
        crop = carnet.convert("RGB").crop(PHOTO_AREA)
        for point in ((2, 2), (crop.width - 3, crop.height - 3), (crop.width // 2, crop.height // 2)):
            r, g, b = crop.getpixel(point)
            self.assertGreater(r, 200)
            self.assertLess(g + b, 80)
        without = self.service.generar_carnet(familiar())
        self.assertIsNone(self.changed(without, PHOTO_AREA))

    def test_expiration_date_format(self):
        self.assertEqual(PersonalService.formato_carnet("2028-10-22"), "22 OCT. 2028")
        self.assertEqual(PersonalService.formato_carnet("2027-09-05"), "05 SET. 2027")

    def test_back_is_scaled_template(self):
        back = self.service.generar_reverso()
        self.assertEqual(back.size, self.template.size)

    def test_rejects_invalid_data(self):
        for data, message in ((familiar(ncal=""), "obligatorio"),
                              (familiar(ncal="12A"), "numeros"),
                              (familiar(nombres=""), "nombres del familiar"),
                              (familiar(titular_apellidos=""), "apellidos del titular"),
                              (familiar(parentesco=""), "parentesco"),
                              (familiar(caducidad=""), "caducidad")):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                self.service.generar_carnet(data)


class NcalFormatTest(unittest.TestCase):
    def test_pads_to_six_digits_and_keeps_longer_numbers(self):
        for value, expected in (("7", "000007"), ("4567", "004567"), (4567, "004567"), (4567.0, "004567"),
                                ("123456", "123456"), ("1006777", "1006777"), (1006777, "1006777"),
                                ("12345678", "12345678"), (" 0042 ", "000042")):
            with self.subTest(value=value):
                self.assertEqual(PersonalService.normalizar_ncal(value), expected)

    def test_seven_digit_number_is_drawn_without_compression(self):
        service = CarnetService()
        seven = service.generar_carnet(familiar(ncal="1006777"))
        six = service.generar_carnet(familiar(ncal="006777"))
        area = text_area("registro", 0)
        diff = ImageChops.difference(seven.convert("RGB").crop(area), six.convert("RGB").crop(area))
        self.assertIsNotNone(diff.getbbox())
