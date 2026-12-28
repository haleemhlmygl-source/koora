"""صور حقيقية مرخصة مجانًا من Wikimedia Commons لأخبار GoalZone.

كل صورة برخصة تسمح الاستخدام التجاري (CC BY / CC BY-SA / CC0 / ملكية
عامة) مع نسبة المصور والرخصة ظاهرة أسفلها في البطاقة وصفحة المقال.
لا تظهر صورة لاعب أو نادٍ إلا على خبر يذكره بالاسم؛ وعند غياب صورة
محددة تُستخدم صورة ملعب/جماهير عامة بوصف عام لا يدّعي علاقة بالخبر،
حتى يحمل كل خبر صورة مرخصة داخل صفحته وفي بطاقته دون تضليل.
"""
import hashlib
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
    (["نيمار"], "Neymar Junior Brazil V Morocco 13 June 2026-40.jpg",
     "نيمار جونيور مع البرازيل", "Bryan Berlin / WikiPortraits · CC BY-SA 4.0"),
    (["دي بروين"], "Kevin De Bruyne Belgium v USA 6 July 2026-034.jpg",
     "كيفين دي بروين مع بلجيكا", "Bryan Berlin / WikiPortraits · CC BY-SA 4.0"),
    (["ساديو ماني", "مانيه"], "Sadio Mane France v Senegal 16 June 2026-450.jpg",
     "ساديو ماني مع السنغال", "Bryan Berlin / WikiPortraits · CC BY-SA 4.0"),
    (["حكيمي"], "Achraf Hakimi France v Morocco 9 July 2026-037.jpg",
     "أشرف حكيمي مع المغرب", "Bryan Berlin / WikiPortraits · CC BY-SA 4.0"),
    (["ليفربول"], "Liverpool anfield road stadium.jpg",
     "ملعب أنفيلد معقل ليفربول", "Arne Müseler / arne-mueseler.com · CC BY-SA 3.0"),
    (["برشلونة", "الكتالوني", "كتالونيا"], "Camp Nou (Joan Gamper 2019).jpg",
     "ملعب كامب نو معقل برشلونة", "Andrés Aburto · CC BY-SA"),
    (["ريال مدريد", "الريال"], "Estadio Santiago Bernabéu - Real Madrid-Monaco.jpg",
     "ملعب سانتياجو برنابيو معقل ريال مدريد", "Badefa · CC0"),
    (["أرسنال", "ارسنال"], "London Emirates Stadium arsenal.jpg",
     "ملعب الإمارات معقل أرسنال", "Arne Müseler / arne-mueseler.com · CC BY-SA 3.0"),
    (["مانشستر سيتي"], "City of Manchester Stadium - panoramio.jpg",
     "ملعب الاتحاد معقل مانشستر سيتي", "Gene Hunt · CC BY 3.0"),
    (["مانشستر يونايتد"], "Manchester United Old Trafford.jpg",
     "ملعب أولد ترافورد معقل مانشستر يونايتد",
     "Arne Müseler / arne-mueseler.com · CC BY-SA 3.0"),
    (["بايرن"], "Allianz Arena, Munich.jpg",
     "ملعب أليانز أرينا معقل بايرن ميونخ", "Travelinho, travelinho.com · CC BY-SA"),
    (["الزمالك"], "Zamalek SC supporters at Cairo International Stadium 2026.jpg",
     "جماهير الزمالك في استاد القاهرة", "عبدالرحمن مصطفى · CC0"),
    (["الأهلي", "الاهلي", "الأهلى"], "Al Ahly Vs Sundowns 2020.jpg",
     "استاد القاهرة قبل مباراة الأهلي", "Crosskimo · CC BY-SA"),
    (["الاتحاد"], "Ittihad stadium, Saudi Arabia, Jeddah.jpg",
     "ملعب الاتحاد في جدة", "Alen Marošević · CC BY-SA"),
    (["منتخب مصر", "الفراعنة"], "Cairo stadium Egypt vs Senegal.jpg",
     "استاد القاهرة قبل مباراة منتخب مصر", "Crosskimo · CC BY-SA"),
]

# صور عامة مرخصة بوصف عام (لا تدّعي أنها من الخبر نفسه).
GENERIC = [
    ("Well lit soccer stadium (Unsplash).jpg",
     "ملعب كرة قدم مضاء ليلًا وسط الجماهير", "Mario Klassen · CC0"),
    ("Cairo International Stadium 2019.jpg",
     "استاد القاهرة الدولي", "Crosskimo · Public domain"),
    ("Crowd in Cairo Stadium.jpg",
     "جماهير في استاد القاهرة", "Citadelite · CC BY-SA 3.0"),
    ("Incheon Soccer Stadium 2.JPG",
     "ملعب كرة قدم", "Waka77 · CC0"),
]

_BY_CATEGORY = {
    "egypt": [GENERIC[1], GENERIC[2], GENERIC[0]],
    "arab": [GENERIC[1], GENERIC[2], GENERIC[0]],
    "africa": [GENERIC[2], GENERIC[1], GENERIC[0]],
    "saudi": [GENERIC[0], GENERIC[3], GENERIC[1]],
    "europe": [GENERIC[0], GENERIC[3]],
}


def _entry(filename, alt, credit):
    return {
        "src": ("https://commons.wikimedia.org/wiki/Special:FilePath/"
                + quote(filename) + "?width=960"),
        "page": ("https://commons.wikimedia.org/wiki/File:"
                 + quote(filename.replace(" ", "_"))),
        "alt": alt,
        "credit": credit,
    }


def photo_for(item):
    """صورة مرخصة لكل خبر: محددة بالاسم إن وُجدت، وإلا عامة بوصف عام."""
    text = f"{item.get('title') or ''} {item.get('excerpt') or ''}"
    for keywords, filename, alt, credit in PHOTOS:
        if any(k in text for k in keywords):
            return _entry(filename, alt, credit)
    pool = _BY_CATEGORY.get(item.get("category"), GENERIC)
    seed = hashlib.md5(str(item.get("id") or item.get("title") or "").encode()).hexdigest()
    filename, alt, credit = pool[int(seed[:8], 16) % len(pool)]
    return _entry(filename, alt, credit)
