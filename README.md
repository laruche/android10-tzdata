# android10-tzdata

*[English version](README.en.md)*

Les règles de fuseaux horaires IANA à jour pour les **appareils Android 10 rootés** qui ne
reçoivent plus de mises à jour. Elles s'installent dans `/data/misc/zoneinfo/current`, sans
modifier `/system`, l'APEX ni dm-verity.

Le projet est né d'un réveil Xiaomi Mi Smart Clock (X04G, firmware d'origine avec Google
Assistant/Cast) qui affichait une heure de trop après le passage du Maroc à UTC+00 permanent
le 2026-09-20 (IANA 2026c). Les jeux fonctionnent sur n'importe quel Android 10
(format de données de fuseaux `003.001`, ICU 63).

## Fonctionnement

Sous Android 10, bionic et libcore cherchent les données de fuseaux dans cet ordre :

1. `/data/misc/zoneinfo/current/` : l'emplacement des mises à jour de règles de fuseaux
2. `/apex/com.android.tzdata/etc/` (ou `com.android.runtime`)
3. `/system/usr/share/zoneinfo/`

Au démarrage, `tzdatacheck` ne conserve `/data/misc/zoneinfo/current` que si son fichier
`distro_version` a la même version majeure de format et des règles plus récentes que la copie
système. Un jeu construit à partir d'une release IANA récente est donc pris en compte, et
supprimer le dossier rétablit les règles du firmware.

Chaque jeu contient :

| Fichier | Contenu |
|---|---|
| `tzdata` | règles IANA compilées avec `zic -b fat` (tzcode de la même release), au format de bionic |
| `icu/icu_tzdata.dat` | ressources de fuseaux ICU de [unicode-org/icu-data](https://github.com/unicode-org/icu-data), empaquetées pour ICU 63 |
| `tzlookup.xml` | correspondance pays → fuseau d'AOSP 2019b (seule la version change) |
| `tz_version`, `distro_version` | `003.001\|<release>\|001`. **`distro_version` est obligatoire**, sinon `tzdatacheck` supprime le dossier au démarrage |

Le générateur a été validé en reconstruisant IANA 2019b et en le comparant à l'APEX d'un
appareil : mêmes 592 fuseaux, même `zone.tab`, et décalages UTC identiques pour chaque
fuseau de 1900 à 2037.

## Releases

Une [GitHub Action quotidienne](.github/workflows/build.yml) :
- vérifie s'il existe une nouvelle release IANA ;
- contrôle les signatures GPG de tzdata et tzcode (clé `7E3792A9D8ACF7D633BC1588ED97E90E62AA7E34`,
  incluse dans [`base/`](base/)) ;
- attend que les fichiers ICU correspondants soient publiés ;
- construit et valide le jeu, puis le publie en release.

Les notes de release indiquent les prochains changements des fuseaux surveillés, ainsi que
tous les fuseaux dont les décalages futurs diffèrent de la release précédente.

Pour être prévenu, suivez le dépôt (*Watch* → *Custom* → *Releases*).

## Installation

Prérequis : Android 10 avec adbd en root (par exemple via un boot patché avec Magisk), et
`adb`, `curl` et `jq` sur la machine hôte.

```sh
device/update_tz.sh -d <ip de l'appareil>:5555      # ou un numéro de série USB
```

Le script :
- télécharge la dernière release et vérifie ses sommes SHA-256 ;
- prépare les fichiers sur l'appareil et les vérifie sur place ;
- les met en place d'un seul coup ;
- demande avant de redémarrer (les applications en cours gardent les anciennes règles
  jusque-là).

Après le redémarrage, vérifiez que `dmesg | grep tzdatacheck` se termine par
`exited with status 0`, et que `adb shell date` affiche le bon décalage.

Retour arrière : `adb shell rm -rf /data/misc/zoneinfo/current && adb reboot`.
Une réinitialisation d'usine supprime aussi la mise à jour.

## Construction en local

```sh
sudo apt install icu-devtools build-essential curl gpg
scripts/fetch_sources.sh [2026f]
ZIC=$PWD/work/tzcode/zic scripts/build_tzset.py work/iana work/icu out/tzset-<version>
scripts/check_tzset.py out/tzset-<version> [jeu précédent]
```

## Notes pour le Xiaomi Mi Smart Clock (X04G)

- Root sur le firmware d'origine : voir
  [Informatic/xiaomi-x04g-research](https://github.com/Informatic/xiaomi-x04g-research)
  (déverrouillage du bootloader avec mtkclient et boot patché avec Magisk). Sauvegardez d'abord
  toute la flash ([octathorp/x04g_tools](https://github.com/octathorp/x04g_tools)).
- Le déverrouillage de `seccfg` a rendu la partition userdata chiffrée illisible
  (« Can't load Android system ») : il a fallu une réinitialisation d'usine, puis reconfigurer
  le réveil dans Google Home.
- Cast règle `persist.sys.timezone` sur le fuseau de l'adresse du domicile
  (`Africa/Casablanca`). Gardez-le : avec les règles à jour, il devient correct.
- **Wi-Fi oublié après une coupure de courant** (constaté et reproduit sur notre réveil rooté ; le mécanisme est celui d'Android 10, a priori sans lien avec le root) : à
  chaque démarrage, Android 10 réécrit `/data/misc/wifi/WifiConfigStore.xml` et son
  `.encrypted-checksum`. Débrancher le réveil peu après le démarrage peut laisser les deux
  fichiers désynchronisés (f2fs ne garde pas toujours les écritures récentes). Au démarrage
  suivant, logcat affiche `Data integrity problem with file: /data/misc/wifi/WifiConfigStore.xml`
  et la liste des réseaux est vidée. Le réveil n'a pas de pile : il revient aussi à une date de
  2021. Google Home peut alors refuser de le reconfigurer (« configuré par quelqu'un d'autre ») :
  **pas besoin de réinitialisation d'usine**. Avec adb en USB, ouvrez l'écran Wi-Fi d'Android
  (`adb shell am start -a android.settings.WIFI_SETTINGS`) et saisissez le mot de passe via
  [scrcpy](https://github.com/Genymobile/scrcpy). Une coupure pendant l'écran orange du
  bootloader, avant le démarrage d'Android, est sans effet. Pour l'éviter : ne pas débrancher le
  réveil dans les minutes qui suivent l'apparition de l'horloge.

## Licences

Scripts : Apache-2.0. Données tz IANA : domaine public. Données ICU : Unicode License v3.
`base/tzlookup-2019b.xml` : généré par AOSP, Apache-2.0.
