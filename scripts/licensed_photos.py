"""صور حقيقية مرخصة مجانًا من Wikimedia Commons لأخبار GoalZone.

كل صورة برخصة تسمح الاستخدام التجاري (CC BY / CC BY-SA / CC0) مع نسبة
المصور والرخصة أسفلها في صفحة المقال. لا تظهر صورة لاعب إلا على خبر
يذكره بالاسم، وعند غياب صورة مناسبة يبقى الغلاف المصمم.
"""
from urllib.parse import quote

# (كلمات مفتاحية، اسم ملف Commons، نص بديل، نسبة المصور والرخصة)
PHOTOS = [
    (["محمد صلاح"], "Mohamed Salah Argentina v Egypt 7 July 2026-152.jpg",
     "محمد صلاح مع منتخب مصر", "Bryan Berlin / WikiPortraits · CC BY-SA 4.0"),
    (["رونالدو"], "Cristiano Ronaldo with Al Nassr, 19 September 2023 - 20.jpg",
     "كريستيانو رونالدو مع النصر", "Mehdi Marizad / Fars Media Corporation · CC BY 4.0"),
    (["ميسي"], "Lionel-Messi-Argentina-2022-FIFA-World-Cup.jpg",
     "ليونيل ميسي مع الأرجنتين", "Hossein Zohrevand / Tasnim · CC BY 4.0"),
    (["مبابي"], "Kylian Mbappe at Real Madrid's game versus Juventus Turin on 22 October 2025 (3).jpeg",
     "كيليان مبابي مع ريال مدريد", "SdHb · CC BY-SA 4.0"),
    (["هالاند"], "2023-10-04 Fußball, Männer, UEFA Champions League, RB Leipzig - Manchester City FC 1DX 2616.jpg",
     "إرلينج هالاند مع مانشستر سيتي", "Steffen Prößdorf · CC BY-SA 4.0"),
    (["يامال"], "Lamine Yamal Argentina v Spain 19 July 2026-214.jpg",
     "لامين يامال", "Bryan Berlin / WikiPortraits · CC BY-SA 4.0"),
    (["فينيسيوس"], "Vinicius Junior Brazil V Morocco 13 June 2026-94.jpg",
     "فينيسيوس جونيور", "Bryan Berlin / WikiPortraits · CC BY-SA 4.0"),
    (["ليفربول"], "Liverpool anfield road stadium.jpg",
     "ملعب أنفيلد معقل ليفربول", "Arne Müseler / arne-mueseler.com · CC BY-SA 3.0"),
    (["برشلونة", "الكتالوني", "كتالونيا"], "Camp Nou (Joan Gamper 2019).jpg",
     "ملعب كامب نو معقل برشلونة", "Andrés Aburto · CC BY-SA"),
    (["ريال مدريد", "الريال"], "Estadio Santiago Bernabéu - Real Madrid-Monaco.jpg",
     "ملعب سانتياجو برنابيو معقل ريال مدريد", "Badefa · CC0"),
    (["أرسنال"], "London Emirates Stadium arsenal.jpg",
     "ملعب الإمارات معقل أرسنال", "Arne Müseler / arne-mueseler.com · CC BY-SA 3.0"),
    (["الزمالك"], "Zamalek SC supporters at Cairo International Stadium 2026.jpg",
     "جماهير الزمالك في استاد القاهرة", "عبدالرحمن مصطفى · CC0"),
    (["الأهلي"], "Al Ahly Vs Sundowns 2020.jpg",
     "استاد القاهرة قبل مباراة الأهلي", "Crosskimo · CC BY-SA"),
]


def photo_for(item):
    """يرجع dict بصورة مرخصة مناسبة لعنوان الخبر ومقتطفه أو None."""
    text = f"{item.get('title') or ''} {item.get('excerpt') or ''}"
    for keywords, filename, alt, credit in PHOTOS:
        if any(k in text for k in keywords):
            return {
                "src": ("https://commons.wikimedia.org/wiki/Special:FilePath/"
                        + quote(filename) + "?width=960"),
                "page": ("https://commons.wikimedia.org/wiki/File:"
                         + quote(filename.replace(" ", "_"))),
                "alt": alt,
                "credit": credit,
            }
    return None
