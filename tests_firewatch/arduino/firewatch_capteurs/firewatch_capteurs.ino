// FireWatch - Arduino Uno utilisé comme convertisseur analogique-numérique.
// A0 : sortie AO du capteur de flamme KY-026 (alimenté en 3,3 V par le Pi)
// A1 : sortie AO du capteur de gaz MQ-2 (alimenté en 5 V par le LM2596 n°1)
// Envoie au Raspberry Pi, par USB, une ligne "flamme;fumee" toutes les 50 ms.
// Valeurs de 0 à 1023. Sur le KY-026, la valeur BAISSE quand une flamme approche.

const int PIN_FLAMME = A0;
const int PIN_FUMEE = A1;
const int MOYENNE = 4;   // nombre de lectures moyennées pour lisser le bruit

int lireMoyenne(int pin) {
  long somme = 0;
  for (int i = 0; i < MOYENNE; i++) {
    somme += analogRead(pin);
    delay(2);
  }
  return somme / MOYENNE;
}

void setup() {
  Serial.begin(115200);
}

void loop() {
  int flamme = lireMoyenne(PIN_FLAMME);
  int fumee = lireMoyenne(PIN_FUMEE);
  Serial.print(flamme);
  Serial.print(';');
  Serial.println(fumee);
  delay(40);
}
