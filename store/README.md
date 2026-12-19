# Magasin PAPP de Cris

Ce [catalogue](https://raw.githubusercontent.com/Vidalcris/ESP32_P4_Launcher/papp-store/store/apps.json) est hébergé sur la branche `papp-store`. Le P4 peut le lire sans compte GitHub. **Tout ce que tu publies ici est public**, y compris les informations intégrées aux binaires. Garde les clés radio et les autres secrets hors de cette branche.

## Sur le P4

1. Télécharge [apps_url.txt](https://raw.githubusercontent.com/Vidalcris/ESP32_P4_Launcher/papp-store/store/update/apps_url.txt). Si un fichier du même nom existe déjà dans `update` sur la microSD, garde une copie de l'original.
2. Place le fichier dans `update/apps_url.txt` à la racine de la microSD. Il contient une seule ligne, l'URL de `apps.json`.
3. Redémarre le P4. Dans le Launcher, vérifie la connexion Wi-Fi et ouvre **Store**.

Le magasin personnel remplace le catalogue en ligne officiel. Les applications installées restent sur la carte et peuvent encore apparaître dans la liste. L'adresse des mises à jour du firmware reste inchangée.

Pour rétablir le magasin officiel, retire uniquement `update/apps_url.txt` de la carte et redémarre.

## Ajouter une application

Dans une copie locale du dépôt sur la branche `papp-store`, dépose le fichier dans [papps](papps/), par exemple `store/papps/chrono.papp`. Utilise un nom de 1 à 23 caractères avant l'extension, commençant par une lettre ou un chiffre. Les lettres ASCII, chiffres, tirets et traits de soulignement sont acceptés.

Tu peux ajouter deux fichiers facultatifs à côté du binaire.

- `chrono.png` pour l'icône, carrée, de 64 à 256 pixels de côté. Le Launcher recommande 88 × 88.
- `chrono.json` pour personnaliser la catégorie et la description, par exemple `{"category":"tools","description":"Chronomètre d’atelier"}`. Les catégories disponibles sont `tools` (par défaut), `games`, `emulators`, `productivity` et `education`.

Sous Windows avec Python 3, lance ces commandes depuis la racine du dépôt.

```powershell
py -3 store/catalogue.py
py -3 store/catalogue.py --check
```

Le script lit le manifeste des PAPP avec [le lecteur du Launcher](../tools/community.py), vérifie les CRC et calcule les tailles, les URL et les empreintes SHA-256. Il écrit uniquement `store/apps.json` en local. L'option `--check` vérifie le résultat sans écrire.

Vérifie les fichiers puis publie ensemble sur la branche `papp-store` les fichiers de l'application et le nouveau `store/apps.json`. Le dépôt d'un fichier seul sur GitHub ne régénère pas le catalogue.

Pour une mise à jour, garde l'identifiant et le nom de fichier, augmente la version `x.y.z` dans le programme, remplace le binaire et régénère le catalogue. Le P4 conserve la même adresse.
