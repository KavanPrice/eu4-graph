# The model

`ontology.ttl` (OWL classes and properties, with descriptions) and `shapes.ttl` (SHACL shapes) as the builder writes them. They are copied here so the model can be read without running a build; the builder regenerates them in `output/` on every run, from `builder/eu4graph/schema.py`.

`ontology.ttl` also declares the `attr:` properties, one per raw field name found in the game's mechanics files (`attr:badboy_factor`, `attr:war_goal`, ...), so its exact content depends on the game version it was built from (see the header comment).
