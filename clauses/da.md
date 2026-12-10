# Klausul om regulering af vejafgifter og bompenge (dansk)

Skabelon. Ikke juridisk rådgivning: lad en advokat gennemgå den for jeres aftale og dens lovvalg.
Udfyld delene i [klammer].

---

**Regulering af vejafgifter og bompenge**

1. De aftalte fragtpriser indeholder en vejafgiftsdel på EUR [beløb] pr. [tur / 100 kg / palle]
   ("grundbeløbet"). Den er knyttet til Sootcase vejafgiftsindeks (toll index), kurv v1, rute
   [rute-id eller BASKET], lastbil [lastbil-id], serie [index_total / index_excl_co2 / index_base_fx]
   ("Indekset"), med basisværdien [værdi] for [måned] ("basisværdien").
2. Fra den første dag i hver [måned / kvartal] er vejafgiftsdelen grundbeløbet × Indeksets værdi for
   [måneden før / kvartalets første måned] ÷ basisværdien, afrundet til hele cent. Reguleringen sker
   både op og ned. Resten af fragtprisen reguleres ikke efter denne klausul.
3. Indeksets værdi for en måned er den seneste værdi offentliggjort for måneden på
   sootcase.org/toll-index eller i GitHub-udgivelserne af majidkabir/toll-index på eller efter
   værdiens `final_from`-dato.
4. Er der ikke offentliggjort en værdi for en måned senest den 20. i den følgende måned, gælder den
   senest offentliggjorte værdi, indtil der kommer en.
5. Offentliggøres Indekset ikke i tre måneder i træk, kan hver part kræve vejafgiftsdelen fastsat
   efter ændringen i de lovbestemte afgifter og takster på ruten, beregnet på rutens offentliggjorte
   forbrug (`usages/v1`), eller parterne aftaler loyalt en erstatning.
6. Afgifter på brændstof (herunder CO2-afgift og EU's ETS2) er ikke omfattet af denne klausul.
