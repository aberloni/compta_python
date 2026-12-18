# Tasks

Les fichiers de tâches sont dans `database/tasks/`.
Un fichier par mois, nommé `YYYY-MM.task`.

## Syntaxe

```
DD: project
DD: project(%)
DD: !project(%)
```

- `DD` — jour du mois (01 à 31)
- `project` — uid du projet
- `(%)` — fraction de journée dans [0, 1] (optionnel) : pas de parenthèses = journée entière, comme `(1)`
- `!` devant le projet — tâche **pour information** : visible dans le calendrier (hachurée), jamais facturée ni comptée dans les totaux

L'ancienne forme `DD: project 0.5` (durée après un espace) reste lue.

## Durée

| Valeur | Signification |
|--------|--------------|
| *(pas de parenthèses)* | journée entière, = `(1)` |
| `(0.5)` ou `(0,5)` | demi-journée |
| `(0.25)` | quart de journée |
| `(0.75)` | trois-quarts |
| `(1/2)` `(1/4)` | fractions |
| `(0)` | présence sans facturation |

## Pour information : `!`

```
12: !merlies(0.5)
```

Le temps est gardé et affiché dans le calendrier, mais la tâche ne compte dans aucune facture (ex. journée déjà payée, ou travaillée sans être facturable).
Dans Google Calendar, un événement `!merlies(0,5)` est importé tel quel en `!merlies(0.5)`.

## Jours off : `OFF`

Une tâche qui commence par le mot `OFF` (majuscules ou minuscules) est un jour off, jamais facturé (bleu dans le calendrier).
Le reste du texte est la raison du jour off, affichée dans le calendrier à la place de « Congé ».

```
12: OFF vacances
13: off(0.5) dentiste
14: off # pont
```

Dans Google Calendar, un événement `OFF vacances` est importé en `12: off # vacances`.

## Commentaires

`#` en début de ligne = commentaire ou jour exclu.

Dans une tâche, tout ce qui suit un `|` (ou un `#`) est un commentaire : seul ce qui est avant compte.

```
16: tinies(0.5) | réunion client
17: OFF vacances | à la montagne     ← raison du jour off : « vacances »
```

Pareil dans les titres d'événements Google Calendar : `merlies(0,5) | réunion` est importé en `merlies(0.5)`.

```
# semaine off
#08: project
#09: project
```

## Exemple

```
# 2026-01

08: micromega
09: micromega

15: micromega
16: tinies(0.5)
16: mirliflore(0.5)

29: micromega(0.25)
29: tinies(0.5)
29: !tinies(0.25)
```
