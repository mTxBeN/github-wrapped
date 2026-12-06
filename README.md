# GitHub Wrapped · Commit Season

Un tableau de bord personnel pour explorer une année d’activité GitHub. Il affiche les contributions, les séries de jours actifs, les commits, les lignes ajoutées et supprimées, les dépôts les plus actifs et les langues utilisées.

## Essayer la démo

Télécharge [commit-season.html](commit-season.html) et ouvre le fichier dans ton navigateur. Le bouton **Classic / Workbench** change le style. Le calendrier peut afficher les contributions, les commits, les lignes modifiées ou les couleurs de chaque dépôt.

Le fichier HTML fonctionne seul et contient aussi le script Python, accessible sous **Sync guide → Download sync script**.

## Importer ses propres données

Il faut Python 3 et le CLI officiel GitHub (`gh`). Depuis le dossier contenant le script, lance les commandes suivantes. La première est nécessaire si le CLI n’est pas encore connecté.

```sh
gh auth login --hostname github.com
python3 sync-github.py
```

Dans le tableau de bord, clique sur **Import JSON** et choisis `commit-season.json`.

Pour inclure des années antérieures et les branches encore présentes sur GitHub, utilise par exemple cette commande.

```sh
python3 sync-github.py --from-year 2024 --all-branches
```

## Données et confidentialité

- Le script interroge GitHub avec les droits de ta session CLI, y compris les dépôts privés accessibles. Il écrit le résultat dans un fichier JSON local.
- Le calendrier des contributions suit les règles de GitHub. Les statistiques par dépôt utilisent les commits attribués à ton compte sur les branches sélectionnées. Avec toutes les branches, un même commit est compté une seule fois par dépôt.
- Le tableau de bord lit le JSON hors ligne. **Export PNG** crée un résumé sans ton pseudo ni les noms de tes dépôts.
- Tu peux partager le HTML seul. Garde ton JSON à part, car il contient les noms et l’activité de tes dépôts privés.

Si tu modifies `sync-github.py`, reporte aussi la modification dans le bloc `bundled-sync-script` du HTML. Ce bloc contient le script complet encodé en Base64.
