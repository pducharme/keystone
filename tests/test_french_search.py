import unicodedata
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest

from keystone.config import Config, SearchTranslationConfig, load_config
from keystone.languages import LANGUAGES, select_language, translate_dictionary
from keystone.ram_tags import RamTagVocabulary
from keystone.search import SearchService
from keystone.search_translation import OllamaTranslator
from keystone.temporal import parse_time_window
from keystone.ucp4 import decode_message, make_request

TZ = ZoneInfo("America/Montreal")
FRENCH = LANGUAGES["fr"]
DUTCH = LANGUAGES["nl"]


def ms(value: str) -> int:
    stamp = datetime.fromisoformat(value)
    return int((stamp if stamp.tzinfo else stamp.replace(tzinfo=TZ)).timestamp() * 1000)


# Thursday 3 December 2026, 17:00 in Montréal.
NOW = ms("2026-12-03 17:00")


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        # Adjectives follow the noun in French and precede it in English.
        ("camion rouge", "red truck"),
        ("voiture blanche", "white car"),
        ("voitures blanches", "white cars"),
        ("chats noirs et chiens bruns", "black cats and brown dogs"),
        ("voiture rouge et blanche", "red and white car"),
        ("char bleu foncé", "dark blue car"),
        ("VUS gris pâle", "light gray SUV"),
        ("fourgon bleu marine", "navy blue van"),
        ("Tesla blanche", "white Tesla"),
        ("moto garée", "parked motorcycle"),
        ("sac à dos rouge", "red backpack"),
        ("porte de garage verte", "green garage door"),
        ("petit chien brun", "small brown dog"),
        # Clothing.
        ("personne avec un manteau bleu", "person wearing a blue coat"),
        ("femme qui porte une tuque noire", "woman wearing a black beanie"),
        ("homme portant une casquette rouge", "man wearing a red cap"),
        ("homme en coton ouaté gris", "man wearing a gray hoodie"),
        ("personne au chandail rouge", "person wearing a red sweater"),
        ("homme à la casquette bleue", "man wearing a blue cap"),
        ("personne en rouge", "person in red"),
        # Québec and standard vocabulary, with or without accents.
        ("pick-up noir stationné dans la rue", "black pickup truck parked in the street"),
        ("camionnette", "pickup truck"),
        ("fourgonnette grise", "gray minivan"),
        ("autobus jaune", "yellow bus"),
        ("vehicule blanc", "white vehicle"),
        ("personne a velo", "person on a bicycle"),
        ("livreur avec un colis", "delivery person with a package"),
        ("facteur devant la porte d'entrée", "postman in front of the front door"),
        ("raton laveur près de la poubelle", "raccoon near the trash can"),
        ("mouffette dans la cour", "skunk in the yard"),
        ("chevreuil sur la pelouse", "deer on the lawn"),
        ("chat noir et blanc sur la galerie", "black and white cat on the porch"),
        ("souffleuse dans l'entree", "snowblower in the driveway"),
        ("deux chiens", "two dogs"),
        # Elision and actions.
        ("l'auto rouge", "the red car"),
        ("L’auto rouge", "the red car"),
        ("quelqu'un s'approche de la porte", "person approaching the door"),
        ("homme qui marche vers la porte", "man walking towards the door"),
        (
            "livreur dépose un colis sur la galerie",
            "delivery person dropping off a package on the porch",
        ),
        ("personne qui porte un sac", "person carrying a bag"),
        ("homme avec son chien", "man with their dog"),
        # Negation.
        ("personne sans casquette", "person without cap"),
        ("homme qui ne porte pas de manteau", "man without coat"),
        ("enfant qui n'a pas de sac à dos", "child without backpack"),
        ("personne qui ne court pas", "person not running"),
        ("pas de voiture dans l'allée", "no car in the driveway"),
        ("aucun colis", "no package"),
        ("personne n'est à la porte", "nobody is at the door"),
        # Names, identifiers, quotes and English words stay as written.
        ("voiture rouge près de Place des Arts", "red car near Place des Arts"),
        (
            "camion AB-123-CD devant Rue de la Montagne",
            "truck AB-123-CD in front of Rue de la Montagne",
        ),
        ('auto rouge "Chat Noir"', 'red car "Chat Noir"'),
        ("camion rouge with my son", "red truck with my son"),
        ("auto parts", "auto parts"),
        ("a red car", "a red car"),
    ],
)
def test_dictionary(query, expected):
    assert translate_dictionary(query, FRENCH, ()) == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        # Noun compounds are explicit phrases; the longest phrase wins.
        ("voiture de police", "police car"),
        ("auto de police blanche", "white police car"),
        ("char de police", "police car"),
        ("voitures de police", "police cars"),
        ("camion de pompiers", "fire truck"),
        ("camion d'incendie rouge", "red fire truck"),
        ("camion de livraison blanc", "white delivery truck"),
        ("camion à ordures", "garbage truck"),
        ("camion de vidanges", "garbage truck"),
        ("autobus scolaire jaune", "yellow school bus"),
        ("bus scolaire", "school bus"),
        ("déneigeuse dans la rue", "snowplow in the street"),
        ("charrue", "snowplow"),
        ("souffleuse", "snowblower"),
        ("dépanneuse", "tow truck"),
        ("remorqueuse devant la maison", "tow truck in front of the house"),
        ("ambulance", "ambulance"),
        ("taxi jaune", "yellow taxi"),
        ("remorque", "trailer"),
        ("roulotte dans l'entrée", "camper in the driveway"),
        ("VTT", "ATV"),
        ("quatre-roues", "ATV"),
        ("motoneige", "snowmobile"),
        ("trottinette", "scooter"),
        ("poussette sur le trottoir", "stroller on the sidewalk"),
        ("tondeuse sur la pelouse", "lawn mower on the lawn"),
        ("boîte aux lettres", "mailbox"),
        ("poubelle", "trash can"),
        ("bac de recyclage", "recycling bin"),
        # Hair and other person attributes.
        ("femme aux cheveux blonds", "woman with blond hair"),
        ("homme aux cheveux bruns", "man with brown hair"),
        ("enfant aux cheveux roux", "child with red hair"),
        ("homme aux cheveux gris", "man with gray hair"),
        ("femme aux cheveux blancs", "woman with white hair"),
        ("homme aux cheveux noirs", "man with black hair"),
        ("homme aux cheveux courts", "man with short hair"),
        ("femme aux cheveux longs et noirs", "woman with long black hair"),
        ("femme aux cheveux blonds et longs", "woman with long blond hair"),
        (
            "homme aux cheveux courts et gris avec un manteau noir",
            "man with short gray hair wearing a black coat",
        ),
        ("homme chauve", "bald man"),
        ("homme avec une barbe", "man with a beard"),
        ("homme à barbe", "man with a beard"),
        ("homme barbu avec une moustache", "bearded man with a mustache"),
        ("personne avec des lunettes de soleil", "person wearing sunglasses"),
        ("femme aux lunettes", "woman wearing glasses"),
        ("femme avec un sac à main", "woman with a handbag"),
        ("homme avec un parapluie", "man with an umbrella"),
        ("cycliste avec un casque", "cyclist wearing a helmet"),
        ("personne avec une capuche", "person wearing a hood"),
        ("homme portant un masque", "man wearing a mask"),
        ("personne avec des gants noirs", "person wearing black gloves"),
        ("femme avec des bottes brunes", "woman wearing brown boots"),
        ("homme en short", "man wearing shorts"),
        ("homme avec une culotte courte", "man wearing shorts"),
        ("femme en jupe", "woman wearing a skirt"),
        ("fille en robe rose", "girl wearing a pink dress"),
        ("homme en jeans", "man wearing jeans"),
        # Wildlife.
        ("écureuil", "squirrel"),
        ("ecureuil", "squirrel"),
        ("mouffette", "skunk"),
        ("marmotte", "groundhog"),
        ("lapin", "rabbit"),
        ("renard", "fox"),
        ("coyote", "coyote"),
        ("ours", "bear"),
        ("orignal", "moose"),
        ("dinde sauvage", "wild turkey"),
        ("oiseau", "bird"),
        ("corneille", "crow"),
        ("corneilles", "crows"),
    ],
)
def test_dictionary_compounds_attributes_and_wildlife(query, expected):
    assert translate_dictionary(query, FRENCH, ()) == expected


def test_dictionary_protects_vehicle_nicknames_case_insensitively():
    assert translate_dictionary("camion rouge à côté de Chat Noir", FRENCH, ("chat noir",)) == (
        "red truck next to Chat Noir"
    )


@pytest.mark.parametrize(
    ("phrase", "start", "end"),
    [
        ("aujourd'hui", "12-03 00:00", "12-03 17:00"),
        ("aujourd’hui", "12-03 00:00", "12-03 17:00"),
        ("hier", "12-02 00:00", "12-03 00:00"),
        ("avant-hier", "12-01 00:00", "12-02 00:00"),
        ("ce matin", "12-03 05:00", "12-03 12:00"),
        ("cet après-midi", "12-03 12:00", "12-03 18:00"),
        ("cet apres-midi", "12-03 12:00", "12-03 18:00"),
        ("ce soir", "12-03 18:00", "12-04 00:00"),
        ("hier soir", "12-02 18:00", "12-03 00:00"),
        ("hier matin", "12-02 05:00", "12-02 12:00"),
        ("cette nuit", "12-02 18:00", "12-03 06:00"),
        ("la nuit dernière", "12-02 18:00", "12-03 06:00"),
        ("la nuit passée", "12-02 18:00", "12-03 06:00"),
        ("cette semaine", "11-30 00:00", "12-03 17:00"),
        ("la semaine dernière", "11-23 00:00", "11-30 00:00"),
        ("la semaine passée", "11-23 00:00", "11-30 00:00"),
        ("la fin de semaine dernière", "11-28 00:00", "11-30 00:00"),
        ("le week-end dernier", "11-28 00:00", "11-30 00:00"),
        ("le mois dernier", "11-03 17:00", "12-03 17:00"),
        ("il y a 3 jours", "11-30 00:00", "12-01 00:00"),
        ("il y a trois jours", "11-30 00:00", "12-01 00:00"),
        ("il y a une heure", "12-03 15:30", "12-03 16:30"),
        ("il y a 2h", "12-03 14:30", "12-03 15:30"),
        ("il y a 30 min", "12-03 16:20", "12-03 16:40"),
        ("il y a une demi-heure", "12-03 16:20", "12-03 16:40"),
        ("depuis 2 heures", "12-03 15:00", "12-03 17:00"),
        ("dans les 3 derniers jours", "11-30 17:00", "12-03 17:00"),
        ("au cours des 24 dernières heures", "12-02 17:00", "12-03 17:00"),
        ("dans la dernière heure", "12-03 16:00", "12-03 17:00"),
        ("la dernière semaine", "11-26 17:00", "12-03 17:00"),
        ("lundi dernier", "11-30 00:00", "12-01 00:00"),
        ("mardi passé", "12-01 00:00", "12-02 00:00"),
        ("ce jeudi", "12-03 00:00", "12-04 00:00"),
        ("lundi soir", "11-30 18:00", "12-01 00:00"),
        ("de lundi à mercredi", "11-30 00:00", "12-03 00:00"),
        ("du lundi au mercredi", "11-30 00:00", "12-03 00:00"),
        ("le 2 décembre", "12-02 00:00", "12-03 00:00"),
        ("le 2 decembre", "12-02 00:00", "12-03 00:00"),
        ("le jeudi 3 décembre", "12-03 00:00", "12-04 00:00"),
        ("le 1er décembre 2026", "12-01 00:00", "12-02 00:00"),
        ("en novembre", "11-01 00:00", "12-01 00:00"),
        ("au mois d'août", "08-01 00:00", "09-01 00:00"),
        ("le 03-12-2026", "12-03 00:00", "12-04 00:00"),
        ("03/12/2026", "12-03 00:00", "12-04 00:00"),
        ("03/12", "12-03 00:00", "12-04 00:00"),
        ("2026-12-01", "12-01 00:00", "12-02 00:00"),
        ("à 15 h 30", "12-03 15:25", "12-03 15:35"),
        ("à 15h30", "12-03 15:25", "12-03 15:35"),
        ("a 15:30", "12-03 15:25", "12-03 15:35"),
        ("15h30", "12-03 15:25", "12-03 15:35"),
        ("vers 8 h", "12-03 07:30", "12-03 08:30"),
        ("vers midi", "12-03 11:30", "12-03 12:30"),
        ("entre 14 h et 16 h", "12-03 14:00", "12-03 16:00"),
        ("entre 14 et 16 h", "12-03 14:00", "12-03 16:00"),
        ("de 9 h à 11 h 30", "12-03 09:00", "12-03 11:30"),
        ("entre midi et 14 h", "12-03 12:00", "12-03 14:00"),
        ("avant midi", "12-03 00:00", "12-03 12:00"),
        ("après 22 h", "12-03 22:00", "12-04 00:00"),
        ("depuis 14 h", "12-03 14:00", "12-03 17:00"),
        ("dès 7 h", "12-03 07:00", "12-03 17:00"),
        ("jusqu'à 9 h", "12-03 00:00", "12-03 09:00"),
        ("hier à 8 h du soir", "12-02 19:55", "12-02 20:05"),
        ("hier entre 23 h et 2 h", "12-02 23:00", "12-03 02:00"),
        ("hier à trois heures", "12-02 02:55", "12-02 03:05"),
    ],
)
def test_french_time_window(phrase, start, end):
    result = parse_time_window(f"Trouve un chien {phrase}", NOW, TZ.key, language=FRENCH)
    assert result["visualQuery"] == "chien"
    assert result["startTime"] == ms(f"2026-{start}")
    assert result["endTime"] == ms(f"2026-{end}")
    assert result["timeTag"]


@pytest.mark.parametrize(
    ("query", "now", "start", "end"),
    [
        ("cette nuit", "2026-03-03 03:00", "2026-03-02 18:00", "2026-03-03 03:00"),
        ("cette nuit", "2026-03-03 21:00", "2026-03-03 18:00", "2026-03-03 21:00"),
        ("la nuit dernière", "2026-03-03 21:00", "2026-03-02 18:00", "2026-03-03 06:00"),
        ("08-03-2026", "2026-03-10 15:00", "2026-03-08 00:00-05:00", "2026-03-09 00:00-04:00"),
        ("01-11-2026", "2026-11-05 15:00", "2026-11-01 00:00-04:00", "2026-11-02 00:00-05:00"),
        (
            "il y a deux heures",
            "2026-03-08 04:15",
            "2026-03-08 00:45-05:00",
            "2026-03-08 01:45-05:00",
        ),
        (
            "dans les deux dernières heures",
            "2026-03-08 04:15",
            "2026-03-08 01:15-05:00",
            "2026-03-08 04:15-04:00",
        ),
        (
            "entre 2 h 30 et 3 h 30",
            "2026-03-08 15:00",
            "2026-03-08 03:00-04:00",
            "2026-03-08 03:30-04:00",
        ),
        (
            "entre 1 h 10 et 1 h 20",
            "2026-11-01 15:00",
            "2026-11-01 01:10-04:00",
            "2026-11-01 01:20-05:00",
        ),
        ("à 1 h 30", "2026-11-01 12:00", "2026-11-01 01:25-04:00", "2026-11-01 01:35-04:00"),
        ("cette nuit", "2026-11-01 12:00", "2026-10-31 18:00-04:00", "2026-11-01 06:00-05:00"),
        (
            "cette nuit entre 23 h et 4 h",
            "2026-03-08 12:00",
            "2026-03-07 23:00-05:00",
            "2026-03-08 04:00-04:00",
        ),
        (
            "la nuit dernière entre 23 h et 2 h",
            "2026-12-03 07:00",
            "2026-12-02 23:00",
            "2026-12-03 02:00",
        ),
        ("cette nuit vers 2 h 30", "2026-12-03 04:00", "2026-12-03 02:00", "2026-12-03 03:00"),
    ],
)
def test_night_and_clock_changes(query, now, start, end):
    result = parse_time_window(f"chien {query}", ms(now), TZ.key, language=FRENCH)
    assert result["visualQuery"] == "chien"
    assert (result["startTime"], result["endTime"]) == (ms(start), ms(end))


@pytest.mark.parametrize(
    ("query", "now"),
    [
        ("auto entre 2 h 10 et 2 h 20", "2026-03-08 12:00"),
        ("auto cette nuit entre 1 h et 3 h", "2026-12-03 19:00"),
    ],
)
def test_empty_explicit_window_is_reported(query, now):
    with pytest.raises(ValueError, match="time window"):
        parse_time_window(query, ms(now), TZ.key, language=FRENCH)


def test_unconsumed_and_named_temporal_text():
    query = 'auto rouge 31-02-2026 31/13 "hier" près de Samedi'
    assert parse_time_window(query, NOW, TZ.key, language=FRENCH, protected_names=("Samedi",)) == {
        "visualQuery": query
    }
    # Keep unmatched local aliases as typed, even when the parser selected another filter.
    assert (
        parse_time_window("chien la semaine dernière ce matin", NOW, TZ.key, language=FRENCH)[
            "visualQuery"
        ]
        == "chien ce matin"
    )


@pytest.mark.parametrize(
    ("query", "default", "expected"),
    [
        ("camion rouge", "en", FRENCH),
        ("voiture blanche hier", "en", FRENCH),
        ("vehicule blanc", "en", FRENCH),
        ("red car hier", "en", FRENCH),
        ("red car il y a 3 jours", "en", FRENCH),
        ("dog à 15 h 30", "en", FRENCH),
        ("trouve un chat", "en", FRENCH),
        ("VUS", "en", FRENCH),
        # A visual signal wins over a day-first date that Dutch also reads.
        ("voiture rouge 03-12-2026", "en", FRENCH),
        ("rode auto 03-12-2026", "en", DUTCH),
        ("rode auto", "en", DUTCH),
        ("rode auto gisteren", "en", DUTCH),
        # Shared or ambiguous words fall back to the configured default.
        ("auto", "en", None),
        ("auto", "fr", FRENCH),
        ("chat", "en", None),
        ("orange taxi", "en", None),
        ("bus", "en", None),
        ("pickup truck", "en", None),
        ("person a 15:30", "en", None),
        ("Place des Arts", "en", None),
        ('white van "Camion Rouge"', "en", None),
        ("person with a pull cart", "en", None),
        ("basketball court", "en", None),
        ("my son at the door", "en", None),
        ("woman in a midi skirt", "en", None),
        ("person who arrive at the door", "en", None),
        ("bear in the yard", "en", None),
        ("person in a violet parka", "en", None),
    ],
)
def test_auto_selection(query, default, expected):
    assert select_language(query, "auto", default, ()) is expected


# English and Dutch queries from the existing tests, plus English words French also uses.
EXISTING_QUERIES = [
    "blue car yesterday",
    "blue car 12/3",
    "kind man in a van",
    "person who rode a bike",
    "rode truck",
    "red car gisteren?",
    "red van 03-12-2026",
    'white van "Rode Auto"',
    "Rode Auto",
    "AB-KAT-12",
    "auto",
    "rode",
    "person who rode past the house",
    "zwarte kat gisteren",
    "witte Tesla vorige week",
    "hond afgelopen nacht",
    "fietser afgelopen twee uur",
    "rode auto gisteren tussen 14 en 16 uur",
    "persoon bij Rode Kruis gisteren",
    "persoon bij New Groene Poort",
    "Rode auto naast witte Tesla NL-123-A",
    "geen witte Tesla AB-123-C bij Jan de Vries",
    "persoon die niks draagt",
    "toon auto's",
    "zoek naar rode auto",
    "find a red car",
    "cyclist rode Alice's bike yesterday",
    "the children rode motorcycles gisteren",
    "rode auto’s gisteren",
    "dog at 3 pm",
    "delivery at 15:30 on december 5",
    "orange cat on the porch last week",
    "taxi in the driveway",
    "pink rose bush in the garden",
    "auto parts store",
    "man in a robe near the garage",
    "ambulance at the door",
    "coyote in the yard",
    "man in a mask",
    "short man with a beard",
    "quad bike in the driveway",
    "man with a moustache",
    "jeans and a hoodie",
    "scooter on the sidewalk",
    "man with short hair yesterday",
]


@pytest.mark.parametrize("query", EXISTING_QUERIES)
@pytest.mark.parametrize("visual_only", [False, True])
def test_registering_french_keeps_english_and_dutch_selection(monkeypatch, query, visual_only):
    with_french = select_language(query, "auto", "en", ("Rode Auto",), visual_only=visual_only)
    monkeypatch.delitem(LANGUAGES, "fr")
    without_french = select_language(query, "auto", "en", ("Rode Auto",), visual_only=visual_only)
    assert with_french is without_french


@pytest.mark.parametrize(
    ("word", "visual", "negation"),
    [
        ("Rouge", True, False),
        ("VUS", True, False),
        ("Sans", True, True),
        ("aucune", True, True),
        ("jamais", True, True),
        ("n'a", False, True),
        ("Tremblay", False, False),
    ],
)
def test_term_classification(word, visual, negation):
    assert FRENCH.is_visual_term(word) is visual
    assert FRENCH.has_negation(word) is negation


def service(config):
    embed = SimpleNamespace(
        embed_text=AsyncMock(return_value=[0.25] * 768), model_name="clip-ViT-L-14", dimensions=768
    )
    svc = SearchService(
        config,
        SimpleNamespace(timezone=TZ.key),
        embed,
        RamTagVocabulary(),
        client_ssl_context=None,
        search_fingerprint=None,
        media_fingerprint="",
    )
    return svc, embed


@pytest.mark.parametrize(
    ("query", "visual"),
    [
        ("chat noir hier", "black cat"),
        ("Tesla blanche la semaine dernière", "white Tesla"),
        ("chien la nuit dernière", "dog"),
        ("cycliste dans les deux dernières heures", "cyclist"),
        ("voiture rouge hier entre 14 h et 16 h", "red car"),
        ("montre-moi les camions blancs hier", "white trucks"),
        ("hier", ""),
    ],
)
async def test_french_nl_parse_wire(monkeypatch, query, visual):
    monkeypatch.setattr("keystone.search.time.time", lambda: NOW / 1000)
    config = Config()
    config.search.language = "fr"
    config.search.translation.enabled = True
    svc, embed = service(config)

    request_id, request = make_request("NL_PARSE", {"querySentence": query})
    response = decode_message(await svc.handle_frame(request))
    assert response.header["id"] == request_id
    assert response.header["errorCode"] == 0
    assert response.body["startTime"] < response.body["endTime"]
    assert {tag for row in response.body["keyTags"] for tag in row["tags"]} <= svc.vocab.tags
    if visual == "red car":
        assert response.body["objectTypes"] == ["vehicle"]
        assert response.body["startTime"] == ms("2026-12-02 14:00")
        assert response.body["endTime"] == ms("2026-12-02 16:00")
    embed.embed_text.assert_awaited_once_with(visual)


@pytest.mark.parametrize("language", ["fr", "auto"])
@pytest.mark.parametrize(
    ("query", "visual", "tag"),
    [
        # The time phrase takes its article with it, so no stray "the" reaches CLIP.
        ("char gris la semaine passée", "gray car", "last_week"),
        ("voiture rouge le mois dernier", "red car", "last_month"),
        ("chien la nuit dernière", "dog", "last_night"),
        ("colis la fin de semaine dernière", "package", "last_weekend"),
        ("la semaine passée char gris", "gray car", "last_week"),
        ("femme aux cheveux blonds hier soir", "woman with blond hair", "yesterday_evening"),
        ("voiture de police le mois passé", "police car", "last_month"),
    ],
)
async def test_pipeline_removes_articles_of_time_phrases(monkeypatch, language, query, visual, tag):
    monkeypatch.setattr("keystone.search.time.time", lambda: NOW / 1000)
    config = Config()
    config.search.language = language
    config.search.translation.enabled = True
    svc, embed = service(config)

    result = await svc._handle_nl_parse({"querySentence": query})
    assert result["timeTag"] == tag
    embed.embed_text.assert_awaited_once_with(visual)


async def test_nickname_resolved_before_semantic_tags():
    config = Config(vehicles={"ABC": "Chat Noir"})
    config.search.language = "fr"
    config.search.translation.enabled = True
    svc, embed = service(config)

    result = await svc._handle_nl_parse({"querySentence": "Chat Noir à côté du fourgon blanc"})
    assert result["keyTags"][0] == {"matchedWord": "Chat Noir", "tags": ["vehicle"]}
    assert result["objectTypes"] == ["vehicle"]
    embed.embed_text.assert_awaited_once_with("Chat Noir next to the white van")


@pytest.mark.parametrize(
    ("language", "enabled", "backend", "expected", "has_time"),
    [
        ("en", True, "dictionary", "auto rouge hier", False),
        ("fr", False, "dictionary", "auto rouge", True),
        ("fr", True, "none", "auto rouge", True),
        ("fr", True, "dictionary", "red car", True),
        ("auto", True, "dictionary", "red car", True),
    ],
)
async def test_language_and_translation_switches(language, enabled, backend, expected, has_time):
    config = Config()
    config.search.language = language
    config.search.translation.enabled = enabled
    config.search.translation.backend = backend
    svc, embed = service(config)
    result = await svc._handle_nl_parse({"querySentence": "auto rouge hier"})
    assert ("startTime" in result) == has_time
    embed.embed_text.assert_awaited_once_with(expected)


def test_yaml_and_env_search_config(tmp_path, monkeypatch):
    file = tmp_path / "config.yaml"
    file.write_text("search:\n  language: FR\n  translation:\n    enabled: true\n")
    config = load_config(file)
    assert config.search.language == "fr"
    assert config.search.translation.enabled

    monkeypatch.setenv("KEYSTONE_SEARCH_LANGUAGE", "auto")
    monkeypatch.setenv("KEYSTONE_SEARCH_AUTO_DEFAULT_LANGUAGE", " Fr ")
    config = load_config(file)
    assert config.search.language == "auto"
    assert config.search.auto_default_language == "fr"


def translator():
    return OllamaTranslator(
        "http://127.0.0.1:11434", "test-model", SearchTranslationConfig(cache_size=256)
    )


@pytest.mark.parametrize(
    ("source", "contradictory", "valid"),
    [
        ("personne sans sac à dos", "person carrying a backpack", "person without a backpack"),
        ("homme qui ne porte pas de manteau", "man in a coat", "man not wearing a coat"),
        ("aucun colis sur la galerie", "a package on the porch", "no package on the porch"),
        ("personne n'est à la porte", "someone at the door", "nobody at the door"),
        ("jamais de voiture", "a car", "never a car"),
    ],
)
async def test_ollama_validates_french_negation(monkeypatch, source, contradictory, valid):
    client = translator()
    request = AsyncMock(side_effect=[contradictory, valid])
    monkeypatch.setattr(client, "_request", request)
    assert await client.translate(source, FRENCH) is None
    assert await client.translate(source, FRENCH) == valid
    assert request.await_count == 2


@pytest.mark.parametrize(
    ("query", "masked", "model_output", "expected"),
    [
        (
            "voiture rouge près de Place des Arts",
            "voiture rouge près de <keep0>",
            "red car near <keep0>",
            "red car near Place des Arts",
        ),
        (
            "Tesla blanche AB-123-CD",
            "<keep0> blanche <keep1>",
            "white <keep0> <keep1>",
            "white Tesla AB-123-CD",
        ),
        (
            "Camion Rouge devant Rue Saint-Denis",
            "Camion Rouge devant <keep0>",
            "red truck in front of <keep0>",
            "red truck in front of Rue Saint-Denis",
        ),
    ],
)
async def test_ollama_masks_french_proper_names(monkeypatch, query, masked, model_output, expected):
    client = translator()
    request = AsyncMock(return_value=model_output)
    monkeypatch.setattr(client, "_request", request)
    assert await client.translate(query, FRENCH) == expected
    request.assert_awaited_once_with(masked, "French")


# Clock qualifiers: "du soir", "du matin", "de l'après-midi", "de la nuit".
@pytest.mark.parametrize(
    ("phrase", "start", "end"),
    [
        ("hier entre 7 h et 9 h du soir", "12-02 19:00", "12-02 21:00"),
        ("entre 7 et 9 du soir", "12-03 19:00", "12-03 21:00"),
        ("à 8 h du soir", "12-03 19:55", "12-03 20:05"),
        ("9 h du matin", "12-03 08:55", "12-03 09:05"),
        ("3 h de l'après-midi", "12-03 14:55", "12-03 15:05"),
        ("3 h de l'apres-midi", "12-03 14:55", "12-03 15:05"),
        ("3 h de l’après-midi", "12-03 14:55", "12-03 15:05"),
        ("vers 7 h du soir", "12-03 18:30", "12-03 19:30"),
        ("à 3 h de la nuit", "12-03 02:55", "12-03 03:05"),
        ("entre 11 h du matin et 2 h de l'après-midi", "12-03 11:00", "12-03 14:00"),
        # One qualifier at the end covers the start only in the same half of the day.
        ("entre 11 h et 2 h de l'après-midi", "12-03 11:00", "12-03 14:00"),
        ("entre 9 h du soir et 2 h du matin", "12-03 21:00", "12-04 02:00"),
        # 24-hour times, noon and midnight keep their meaning.
        ("à 19 h", "12-03 18:55", "12-03 19:05"),
        ("vers midi", "12-03 11:30", "12-03 12:30"),
        ("12 h du soir", "12-03 11:55", "12-03 12:05"),
        ("23 h du soir", "12-03 22:55", "12-03 23:05"),
        ("avant minuit", "12-03 00:00", "12-03 23:59"),
        ("hier jusqu'à minuit", "12-02 00:00", "12-02 23:59"),
    ],
)
def test_clock_qualifiers(phrase, start, end):
    result = parse_time_window(f"chien {phrase}", NOW, TZ.key, language=FRENCH)
    assert result["visualQuery"] == "chien"
    assert (result["startTime"], result["endTime"]) == (ms(f"2026-{start}"), ms(f"2026-{end}"))


@pytest.mark.parametrize(
    "query", ["chien midi du soir", "chien 0 h du soir", "chien minuit du matin"]
)
def test_odd_clock_qualifiers_do_not_fail(query):
    assert "visualQuery" in parse_time_window(query, NOW, TZ.key, language=FRENCH)


@pytest.mark.parametrize("language", ["fr", "auto"])
async def test_pipeline_clock_qualifier(monkeypatch, language):
    monkeypatch.setattr("keystone.search.time.time", lambda: NOW / 1000)
    config = Config()
    config.search.language = language
    config.search.translation.enabled = True
    svc, embed = service(config)

    result = await svc._handle_nl_parse(
        {"querySentence": "voiture rouge hier entre 7 h et 9 h du soir"}
    )
    assert (result["startTime"], result["endTime"]) == (
        ms("2026-12-02 19:00"),
        ms("2026-12-02 21:00"),
    )
    embed.embed_text.assert_awaited_once_with("red car")


# English text with French homographs or name elisions stays English.
@pytest.mark.parametrize(
    "query",
    [
        "person near d'Angelo yesterday",
        "woman wearing a jean jacket yesterday",
        "man near L'Oreal store",
        "a chat on the porch",
        "woman in a robe",
        "the court",
        "a pull cart in the driveway",
        "a grand piano on the porch",
        "a quad in the yard",
        "a petite woman at the door",
        "the terrain behind the house",
    ],
)
def test_english_homographs_are_not_french(query):
    assert select_language(query, "auto", "en", ()) is None
    assert select_language(query, "auto", "en", (), visual_only=True) is None


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("person near d'Angelo", "person near d'Angelo"),
        ("woman wearing a jean jacket", "woman wearing a jean jacket"),
        ("a chat on the porch", "a chat on the porch"),
        ("woman in a robe", "woman in a robe"),
        ("a pull cart", "a pull cart"),
        ("my son at the door", "my son at the door"),
        # French uses of the same words still translate.
        ("chat noir", "black cat"),
        ("femme en robe rouge", "woman wearing a red dress"),
        ("homme qui a son chien", "man with their dog"),
        ("personne qui court", "person running"),
        ("un jean bleu", "a blue jeans"),
        ("l'auto rouge", "the red car"),
    ],
)
def test_english_homographs_in_configured_french(query, expected):
    assert translate_dictionary(query, FRENCH, ()) == expected


@pytest.mark.parametrize("language", ["fr", "auto"])
@pytest.mark.parametrize(
    ("query", "visual"),
    [
        ("person near d'Angelo yesterday", "person near d'Angelo"),
        ("woman wearing a jean jacket yesterday", "woman wearing a jean jacket"),
    ],
)
async def test_pipeline_keeps_english_homographs(monkeypatch, language, query, visual):
    monkeypatch.setattr("keystone.search.time.time", lambda: NOW / 1000)
    config = Config()
    config.search.language = language
    config.search.translation.enabled = True
    svc, embed = service(config)

    result = await svc._handle_nl_parse({"querySentence": query})
    assert result["timeTag"] == "yesterday"
    embed.embed_text.assert_awaited_once_with(visual)


@pytest.mark.parametrize(
    "query",
    [
        "personne près de la Place d'Youville hier",
        "une personne hier soir",
        "véhicule près de l'entrée ce matin",
        "chat noir",
        "voiture de Jean Tremblay hier",
        "un jean bleu",
    ],
)
def test_french_queries_stay_french(query):
    assert select_language(query, "auto", "en", ()) is FRENCH


# "ne ... que" and "rien que" mean "only" and are not negations.
@pytest.mark.parametrize(
    ("query", "expected", "negation"),
    [
        ("il n'y a que des voitures", "only cars", False),
        ("personne ne portant qu'un manteau rouge", "person wearing only a red coat", False),
        ("rien que des camions", "only trucks", False),
        ("homme portant seulement une casquette", "man wearing only a cap", False),
        ("il n'y a pas que des voitures", None, True),
        ("pas de voiture", "no car", True),
        ("aucune personne", "no person", True),
        ("sans manteau", "without coat", True),
        ("personne ne passe", None, True),
    ],
)
def test_restrictive_ne_que(query, expected, negation):
    if expected is not None:
        assert translate_dictionary(query, FRENCH, ()) == expected
    assert FRENCH.has_negation(query) is negation


async def test_ollama_accepts_restrictive_without_negation(monkeypatch):
    client = translator()
    request = AsyncMock(return_value="only cars")
    monkeypatch.setattr(client, "_request", request)
    assert await client.translate("il n'y a que des voitures", FRENCH) == "only cars"


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("camion de déneigement", "snowplow truck"),
        ("camion de deneigement", "snowplow truck"),
        ("camions de déneigement", "snowplow trucks"),
        ("camion à neige", "snowplow truck"),
        ("gratte dans la rue", "snowplow in the street"),
        ("déneigeuse", "snowplow"),
        ("deneigeuse", "snowplow"),
        ("chasse-neige", "snowplow"),
        ("chasse-neige jaune", "yellow snowplow"),
        ("déneigement", "snow removal"),
    ],
)
def test_snow_removal_vocabulary(query, expected):
    assert translate_dictionary(query, FRENCH, ()) == expected


# search.py normalizes to NFC, so decomposed accents behave like composed ones.
@pytest.mark.parametrize(
    "query",
    [
        "camion de déneigement hier après-midi",
        "véhicule près de l'entrée ce matin",
        "voiture rouge le 2 décembre",
        "personne à 15 h 30",
        "femme aux cheveux châtains",
    ],
)
def test_decomposed_accents_after_nfc(query):
    decomposed = unicodedata.normalize("NFD", query)
    assert decomposed != query
    composed = unicodedata.normalize("NFC", decomposed)
    assert select_language(composed, "auto", "en", ()) is FRENCH
    result = parse_time_window(composed, NOW, TZ.key, language=FRENCH)
    assert result == parse_time_window(query, NOW, TZ.key, language=FRENCH)
    assert translate_dictionary(result["visualQuery"], FRENCH, ()) == translate_dictionary(
        parse_time_window(query, NOW, TZ.key, language=FRENCH)["visualQuery"], FRENCH, ()
    )


@pytest.mark.parametrize("language", ["fr", "auto"])
async def test_pipeline_decomposed_accents(monkeypatch, language):
    monkeypatch.setattr("keystone.search.time.time", lambda: NOW / 1000)
    config = Config()
    config.search.language = language
    config.search.translation.enabled = True
    svc, embed = service(config)

    query = unicodedata.normalize("NFD", "camion de déneigement hier après-midi")
    result = await svc._handle_nl_parse({"querySentence": query})
    assert result["timeTag"] == "yesterday_afternoon"
    embed.embed_text.assert_awaited_once_with("snowplow truck")
