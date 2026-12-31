import { expect, test } from "vitest";
import { ift, jour, quantite, dateHeure, siret, taille } from "./format";

test("les dates sont à l'heure de Paris", () => {
  expect(dateHeure("2027-01-01T23:30:00Z")).toBe("02/01/2027 à 00:30");
  expect(dateHeure("2027-07-01T12:00:00Z")).toBe("01/07/2027 à 14:00");
});

test("le SIRET est groupé sans perdre de chiffre", () => {
  expect(siret("73282932000074")).toBe("732\u00a0829\u00a0320\u00a000074");
});

test("les tailles sont lisibles", () => {
  expect(taille(512)).toBe("512\u00a0octets");
  expect(taille(94_208)).toBe("94\u00a0ko");
  expect(taille(1_500_000)).toBe("1,5\u00a0Mo");
});

test("une dose ne passe pas par un flottant", () => {
  expect(quantite("0.066", "L/ha")).toBe("0,066\u00a0L/ha");
  expect(quantite("12.5", null)).toBe("12,5");
  expect(jour("2027-01-15")).toBe("15/01/2027");
});

test("IFT-4, un IFT est arrondi à deux décimales", () => {
  expect(["0.8333", "1.0050", "12.3456", "0.0000", "0", "0.0050"].map(ift)).toEqual([
    "0,83",
    "1,01",
    "12,35",
    "0,00",
    "0,00",
    "0,01",
  ]);
  expect(ift("0.0049")).toBe("<\u00a00,01");
});
