# Interface de Zabantu

Propriétaire : le responsable du dépôt. Régime : vivant (mis à jour dans le même commit que l'écran ou le style concerné).

## Hiérarchie des couleurs

Valeurs : [couleurs.css](site_web/static/site_web/css/couleurs.css). Application aux boutons, champs, badges et alertes : [theme.css](site_web/static/site_web/css/theme.css). Les deux sont chargés par le site public, le backoffice et l'espace participant.

| Niveau | Couleur | Emploi | À ne pas faire |
|--------|---------|--------|----------------|
| 1. Action principale | Vert plein (`action`) | `btn-primary` : une fois par écran ou par carte | Deux boutons pleins côte à côte pour deux choix différents |
| 2. Action secondaire | Contour vert | `btn-outline-primary` | |
| 3. Action neutre | Contour gris-vert | `btn-outline-secondary` : retour, annuler, filtre | |
| 4. Mise en avant | Brun (`secondary`) | Don, inscriptions ouvertes, surtitres, programme Gɛlɛkan | L'employer pour un bouton ordinaire : le don ne se verrait plus |
| 5. États | Vert foncé, ambre, rouge | Badges (texte et fond de la même famille), messages, suppression | Colorer un élément qui n'a pas d'état |

- **Textes** : titre `dark`, texte courant `texte`, information d'appui `texte-secondaire`. Rien d'autre.
- **Fonds** : page `fond-page`, carte `blanc`, bloc dans une carte `fond-bloc`, étiquette neutre `fond-doux`.
- **Bordures** : `bordure` pour séparer, `bordure-champ` pour un champ ou un bouton.
- `primary` est la couleur de marque des bandeaux et des filets. Jamais pour du texte ni sous du texte blanc courant : contraste insuffisant (4,1).
- En petit texte, le brun s'emploie dans sa version `secondary-fonce`.
- Rouge plein : suppression et compteur de ce qui attend une action, seulement.
- Pas de bleu, sauf les marques extérieures des boutons de partage.
- L'information ne passe jamais par la couleur seule : un mot ou une icône l'accompagne.

Contraste minimal du texte : 4,5. `zabantu/tests_css.py` le vérifie pour les couples de la palette, et refuse toute couleur écrite hors de `couleurs.css`.
