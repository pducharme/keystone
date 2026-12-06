# French Find Anything search

English is the default. To enable offline French search, add this to `config.yaml` and restart Keystone.

```yaml
search:
  language: fr
  translation:
    enabled: true
    backend: dictionary
```

Keystone parses time expressions in the controller's timezone and translates the visual terms before they reach CLIP. The existing CLIP model, Protect RAM tags, and search response are reused. Existing events are searchable with their current embeddings.

| Example | What Keystone searches for |
| --- | --- |
| `camion rouge`, `voiture blanche`, `char bleu foncé` | Red truck, white car, dark blue car |
| `personne avec un manteau bleu`, `femme qui porte une tuque noire` | Person wearing a blue coat, woman wearing a black beanie |
| `livreur avec un colis`, `facteur devant la porte d'entrée` | Delivery person with a package, postman in front of the front door |
| `chat noir hier` | Black cat, during yesterday in the controller's timezone |
| `Tesla blanche la semaine dernière` | White Tesla, Monday through Sunday of the previous calendar week |
| `chien cette nuit` | Dog, from 18:00 yesterday through 06:00 today, up to the current time |
| `cycliste dans les deux dernières heures` | Cyclist, during the previous two elapsed hours |
| `voiture rouge hier entre 14 h et 16 h` | Red car, yesterday between 14:00 and 16:00 |
| `fourgon le 03-12-2026`, `fourgon hier à 15 h 30` | Van on 3 December 2026 or within five minutes of 15:30 yesterday |

French puts most adjectives after the noun. The dictionary moves colours, shades and `garé`/`stationné` in front of a known noun, so `voiture rouge et blanche` becomes `red and white car` and `moto garée` becomes `parked motorcycle`. Gender and plural forms are listed explicitly (`blanc`, `blanche`, `blancs`, `blanches`), and every word is also accepted without accents (`vehicule`, `velo`, `entree`). Elided articles such as `l'auto` and `d'entrée` are split before translation.

The vocabulary covers standard French and common Québec usage: `char`, `auto`, `pick-up`, `camionnette` (pickup truck), `fourgonnette` (minivan), `VUS` (SUV), `autobus`, `tuque`, `coton ouaté` (hoodie), `chandail`, `casquette`, `galerie` (porch), `entrée` (driveway), `mouffette`, `chevreuil`, `orignal`, `marmotte`, `souffleuse`, `charrue` and `déneigeuse` (snowplow), `roulotte` (camper), `VTT` or `quatre-roues` (ATV) and `motoneige`. Common compounds are translated as one phrase: `voiture de police` (police car), `camion de pompiers`, `autobus scolaire`, `camion de vidanges`, `dépanneuse` (tow truck), `boîte aux lettres` and `bac de recyclage`.

Person attributes include hair (`femme aux cheveux longs et blonds` becomes `woman with long blond hair`), `chauve`, `barbu`, `barbe`, `moustache`, and worn items such as `lunettes (de soleil)`, `casque`, `capuche`, `masque`, `gants`, `bottes`, `short`, `jupe`, `robe` and `jeans` (`femme aux lunettes` becomes `woman wearing glasses`).

Other supported time expressions include `aujourd'hui`, `avant-hier`, `ce matin`, `cet après-midi`, `ce soir`, `hier soir`, `la nuit dernière`, `cette semaine`, `la semaine passée`, `la fin de semaine dernière`, `le week-end dernier`, `il y a 3 jours`, `il y a une demi-heure`, `il y a 2h`, `depuis 2 heures`, `au cours des 24 dernières heures`, `lundi dernier`, `mardi passé`, `ce jeudi`, `du lundi au mercredi`, `le 1er mars 2026`, `en novembre` and `au mois d'août`. Clock times use French notation (`15 h 30`, `15h30`, `15:30`, `midi`, `minuit`) after `à`, `vers`, `avant`, `après`, `depuis`, `dès` and `jusqu'à`, or as ranges with `entre … et …` and `de … à …`. A compact time such as `15h30` needs no preposition. `8 h du soir` is 20:00. Dates are day first and accept `-` or `/` as separators; ISO dates (`2026-12-03`) also work. For `cette nuit`, Keystone uses the most recent overnight period (18:00–06:00) and caps it at the current time.

Rolling durations and the tolerance around an exact time use elapsed time. Calendar days and overnight periods use the controller's local clock. Daylight-saving transitions are handled as described in [Dutch Find Anything search](dutch-search.md).

## Translation and language selection

- `dictionary` covers common camera objects, colours, clothing, actions, and inflections. It leaves unsupported words in the query and runs locally without additional models. Keystone preserves recognized multiword names such as `Place des Arts`, `Rue de la Montagne` or `Place d'Youville`, and identifiers such as `AB-123-CD`. Known vehicle brands can still be paired with colours in either order, as in `Tesla blanche`. For unknown names that resemble descriptions or time expressions, use quotes to preserve the entire phrase.
- `none` or `translation.enabled: false` keeps the original visual text while still parsing French times when French is selected.
- `ollama` works as described for Dutch, with French named as the source language.
- `language: auto` looks for Dutch and French vocabulary and time expressions, including in mixed queries such as `red car hier`. A visual word is stronger evidence than a date form shared by both languages, so `voiture rouge 03-12-2026` is French. Words that are also English or Dutch, such as `auto`, `chat`, `bus`, `taxi`, `orange` or `rose`, are not evidence on their own, so a query of only those words uses `auto_default_language` (English by default). For consistently French searches, use `language: fr`.

Keystone checks for common negation words such as `sans`, `pas`, `aucun`, `rien`, `jamais` and `n'` in the source and translation. The dictionary keeps negation in the translated text (`homme qui ne porte pas de manteau` becomes `man without coat`). Negation scope and exclusion of objects remain limitations of CLIP search. The restrictive `ne ... que` is not negation: `il n'y a que des voitures` becomes `only cars` and `ne portant qu'un manteau rouge` becomes `wearing only a red coat`.

The settings and environment variables are the same as for [Dutch search](dutch-search.md); use `fr` as the language code.

## Troubleshooting French search

- For French terms that stay untranslated, check that translation is enabled and that `language: fr` selects the expected parser. Try a simple query such as `camion rouge` first. The dictionary covers common camera vocabulary and can leave unfamiliar words or constructions in French.
- `depuis` followed by a number and a full unit is a duration (`depuis 2 heures` is the last two hours). With `h` or minutes it is a clock time (`depuis 14 h`, `depuis 14 h 30`).
- `le mois dernier` is the previous elapsed month, as in English `last month`, not the previous calendar month.
- A day-part qualifier sets the clock half: `7 h du soir` is 19:00, `3 h de l'après-midi` is 15:00, and `du matin` or `de la nuit` keep the hour as written. A single qualifier after a range applies to both bounds when the hours are in order (`entre 7 h et 9 h du soir` is 19:00 to 21:00). The accent is optional. A qualifier that does not fit the hour, such as `15 h du matin`, keeps the written hour. `avant minuit` ends at 23:59 the same day.
- Snow-removal words translate to `snowplow`: `chasse-neige`, `déneigeuse`, `charrue` and `gratte`, and `camion de déneigement` or `camion à neige` to `snowplow truck`.
- English words that are also French, such as `jean`, `robe`, `short`, `parka` or `masque`, stay English after an English determiner (`a jean jacket`) and English elisions such as `d'Angelo` are kept as names. With `language: auto` such a query stays English; with `language: fr` its text is left unchanged.
- Known gaps: a date in one language and the description in the other (`voiture rouge gisteren`) keeps only the selected language's time words, so the time filter is lost. A lone capitalized `Claire` is read as the colour, so quote the name. `un jean bleu` becomes `a blue jeans`.
- If the time window looks wrong, check the Protect controller timezone and try a single explicit expression such as `hier entre 14 h et 16 h`. Keystone returns one contiguous time window per search.
