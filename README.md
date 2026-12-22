# BeamNG Mod Loader

## Lancement
Double-cliquez sur `Lancer.bat`. Python 3 doit être installé.

## Mise a jour automatique
Au démarrage, l’application vérifie le fichier `version.txt` du dépôt GitHub
`LukeCOULON/beamng_mod_manage`. Si une version plus récente est disponible et que
`"auto_update": true` est défini dans `config.json`, l’application prépare la mise
à jour, redémarre via `Lancer.bat` et conserve les données locales suivantes :
`config.json`, `mods_registry.json`, `beamng_loader.log` et `versions/`.

La vérification peut aussi être lancée depuis l’option `[9]` du menu principal.
Cette action applique une mise à jour manuelle même si `auto_update` est à `false`.
La version locale est lue dans `version.txt` à la racine du programme.

## Fonctions
- Installe une archive ZIP depuis un chemin saisi ou glissé dans la console.
- Détecte un véhicule grâce à `vehicles/<nom>/info.json`.
- Détecte une map si l'archive contient `levels/`.
- Classe les autres archives dans `ui-pluging`.
- Scanne les ZIP déjà présents dans le dossier BeamNG.
- Enregistre les mods et leurs versions dans `mods_registry.json`.
- Conserve les archives de versions dans le dossier `versions/` du programme.
- Permet de réactiver un mod désactivé ou une version enregistrée.
- Désactive ou supprime un mod enregistré.
- Nettoie automatiquement les caches et configurations obsolètes des mods désactivés ou supprimés.

## Important : dates
Pour les archives déjà présentes avant le premier scan, leur vraie date d'installation ne peut pas être déduite de façon fiable. Le registre conserve donc `added_at: null` et renseigne `detected_at` avec la date du premier scan. Les nouvelles versions installées par le programme reçoivent une date `added_at`.

## Changer le chemin BeamNG
Modifier `beamng_mods_dir` dans `config.json`.
Modifier `beamng_profile_dir` pour indiquer le dossier profil BeamNG utilisé pour les saves et caches.
Le nettoyage automatique peut être désactivé avec `"auto_clean_caches": false`.
Les mises à jour automatiques peuvent être désactivées avec `"auto_update": false`.

## Organisation
Les archives actives sont copiées dans :
- `mods/vehicules/<marque_en_minuscule>/`
- `mods/map/`
- `mods/ui-pluging/`

Les copies historiques sont stockées hors du dossier mods du jeu, dans `versions/`, afin de ne pas présenter plusieurs variantes du même mod au jeu en même temps.

## Précautions
Le programme copie les ZIP sans les extraire. Il ne supprime pas automatiquement les anciens fichiers. Lors d'un remplacement, l'ancienne version reste dans `versions/` si elle avait été installée avec le programme. Pour les mods détectés au premier scan, la version existante est référencée à son emplacement d'origine.
