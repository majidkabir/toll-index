# Mautgleitklausel (deutsch)

Vorlage. Keine Rechtsberatung: lassen Sie sie für Ihren Vertrag und dessen Recht anwaltlich prüfen.
Die Teile in [Klammern] ausfüllen.

---

**Anpassung des Mautanteils (Kostenelementeklausel)**

1. Die vereinbarten Frachtpreise enthalten einen Mautanteil von EUR [Betrag] je [Fahrt / 100 kg /
   Palette] (der „Basis-Mautanteil"). Er ist ein gesondert ausgewiesenes Kostenelement und an den
   Sootcase-Mautindex (toll index) gebunden: Warenkorb v1, Strecke [Strecken-ID oder BASKET],
   Lkw [Lkw-ID], Reihe [index_total / index_excl_co2 / index_base_fx] (der „Index"), mit dem
   Basiswert [Wert] für [Monat] (der „Basiswert").
2. Ab dem ersten Tag jedes [Monats / Quartals] beträgt der Mautanteil den Basis-Mautanteil × den
   Indexwert für [den Vormonat / den ersten Monat des Quartals] ÷ den Basiswert, auf Cent gerundet.
   Die Anpassung erfolgt nach oben wie nach unten. Der übrige Frachtpreis wird durch diese Klausel
   nicht verändert.
3. Indexwert eines Monats ist der neueste für diesen Monat auf sootcase.org/toll-index oder in den
   GitHub-Releases von majidkabir/toll-index veröffentlichte Wert, an oder nach seinem
   `final_from`-Datum.
4. Ist für einen Monat bis zum 20. des Folgemonats kein Wert veröffentlicht, gilt der zuletzt
   veröffentlichte Wert, bis einer vorliegt.
5. Wird der Index drei Monate in Folge nicht veröffentlicht, kann jede Partei verlangen, dass der
   Mautanteil nach der Änderung der gesetzlichen Mautsätze auf der Strecke festgesetzt wird,
   berechnet mit den veröffentlichten Nutzungsdaten der Strecke (`usages/v1`), oder die Parteien
   vereinbaren nach Treu und Glauben einen Ersatz.
6. Steuern und Abgaben auf Kraftstoff (einschließlich nationaler CO2-Preise und des EU-ETS2) sind
   nicht Gegenstand dieser Klausel.
