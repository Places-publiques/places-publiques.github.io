"""Test estático de los workflows de GitHub Actions (sin PyYAML: texto y expresiones regulares)."""

import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
WF = RAIZ / ".github" / "workflows"


def leer(nombre):
    return (WF / nombre).read_text(encoding="utf-8")


def cabecera(texto):
    """Parte del workflow anterior a ``jobs:``."""
    return texto.split("\njobs:", 1)[0]


def jobs(texto):
    """Diccionario nombre_de_job -> bloque de texto (jobs a 2 espacios de sangría)."""
    cuerpo = texto.split("\njobs:", 1)[1]
    partes = re.split(r"^  ([A-Za-z0-9_-]+):\s*$", cuerpo, flags=re.M)
    return {partes[i]: partes[i + 1] for i in range(1, len(partes), 2)}


def permisos(bloque):
    """Permisos declarados en el bloque ``permissions:`` de un job o de la cabecera."""
    m = re.search(r"^(\s*)permissions:\s*\n((?:\1\s+[a-z-]+:\s*[a-z]+\s*\n)+)", bloque, re.M)
    if not m:
        return {}
    return dict(re.findall(r"([a-z-]+):\s*([a-z]+)", m.group(2)))


class ComunWorkflows:
    nombre = None

    def setUp(self):
        self.texto = leer(self.nombre)
        self.jobs = jobs(self.texto)

    def test_permisos_de_workflow_solo_lectura(self):
        self.assertEqual(permisos(cabecera(self.texto)), {"contents": "read"})

    def test_acciones_oficiales_fijadas_por_sha_con_version(self):
        lineas = re.findall(r"uses:\s*(.+)", self.texto)
        self.assertTrue(lineas)
        for linea in lineas:
            self.assertRegex(linea.strip(), r"^actions/[a-z-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+$", linea)

    def test_misma_version_de_cada_accion_en_todo_el_workflow(self):
        pares = re.findall(r"uses:\s*(actions/[a-z-]+)@([0-9a-f]{40})", self.texto)
        por_accion = {}
        for accion, sha in pares:
            por_accion.setdefault(accion, set()).add(sha)
        for accion, shas in por_accion.items():
            self.assertEqual(len(shas), 1, accion)

    def test_despliegue_sin_credenciales_persistidas(self):
        bloque = self.jobs["desplegar"]
        self.assertIn("actions/checkout@", bloque)
        self.assertRegex(bloque, r"persist-credentials:\s*false")

    def test_sin_propietario_ni_url_de_github(self):
        self.assertNotIn("github.io", self.texto)
        self.assertNotIn("github.com/", self.texto)

    def test_pages_e_id_token_solo_en_despliegue(self):
        for nombre, bloque in self.jobs.items():
            p = permisos(bloque)
            if nombre == "desplegar":
                self.assertEqual(p.get("pages"), "write")
                self.assertEqual(p.get("id-token"), "write")
                self.assertIn("actions/deploy-pages@", bloque)
                self.assertIn("actions/upload-pages-artifact@", bloque)
                self.assertIn("actions/configure-pages@", bloque)
                self.assertRegex(bloque, r"environment:\s*\n\s+name:\s*github-pages")
                self.assertRegex(bloque, r"path:\s*\.?/?site/?\s*$|path:\s*site\s*\n")
            else:
                self.assertNotIn("pages", p, nombre)
                self.assertNotIn("id-token", p, nombre)
                self.assertNotIn("deploy-pages", bloque, nombre)
        self.assertNotIn("pages: write", cabecera(self.texto))
        self.assertNotIn("id-token", cabecera(self.texto))

    def test_cada_job_declara_permisos(self):
        for nombre, bloque in self.jobs.items():
            self.assertTrue(permisos(bloque), nombre)


class TestActualizar(ComunWorkflows, unittest.TestCase):
    nombre = "actualizar.yml"

    def test_cron_diario_y_manual(self):
        self.assertRegex(self.texto, r"schedule:\s*\n\s*-\s*cron:\s*[\"']17 5 \* \* \*[\"']")
        self.assertRegex(cabecera(self.texto), re.compile(r"^\s+workflow_dispatch:", re.M))

    def test_jobs(self):
        self.assertEqual(set(self.jobs), {"actualizar", "desplegar"})

    def test_contents_write_solo_en_actualizar(self):
        self.assertEqual(permisos(self.jobs["actualizar"]), {"contents": "write"})
        for nombre, bloque in self.jobs.items():
            if nombre != "actualizar":
                self.assertNotEqual(permisos(bloque).get("contents"), "write", nombre)
        self.assertNotIn("contents: write", cabecera(self.texto))

    def test_actualizar_ejecuta_script_y_commit_condicional(self):
        b = self.jobs["actualizar"]
        self.assertIn("python3 scripts/fetch_plazas.py", b)
        self.assertIn("git diff --cached --quiet", b)
        self.assertIn('user.name="Plazas públicas"', b)
        self.assertIn('user.email="plazas-publicas@example.invalid"', b)
        self.assertIn("GITHUB_OUTPUT", b)

    def test_desplegar_tras_actualizar_si_hubo_cambios_o_manual(self):
        b = self.jobs["desplegar"]
        self.assertRegex(b, r"needs:\s*actualizar")
        self.assertIn("needs.actualizar.outputs.cambios == 'true'", b)
        self.assertIn("github.event_name == 'workflow_dispatch'", b)
        # Debe publicar el commit recién hecho, no el SHA que disparó el workflow.
        self.assertIn("ref: ${{ github.ref_name }}", b)


class TestPages(ComunWorkflows, unittest.TestCase):
    nombre = "pages.yml"

    def test_push_a_main(self):
        self.assertRegex(cabecera(self.texto), r"push:\s*\n\s+branches:\s*\[\s*main\s*\]")

    def test_concurrencia_pages(self):
        self.assertRegex(self.texto, r"concurrency:\s*\n\s+group:\s*pages")

    def test_ninguno_escribe_contenido(self):
        self.assertNotIn("contents: write", self.texto)

    def test_ejecuta_ambas_baterias_antes_de_desplegar(self):
        self.assertIn("python3 -m unittest discover -s tests", self.texto)
        self.assertIn("node --test tests/", self.texto)
        self.assertRegex(self.jobs["desplegar"], r"needs:\s*tests")


if __name__ == "__main__":
    unittest.main()
