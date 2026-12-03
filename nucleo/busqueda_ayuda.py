"""Búsqueda local de palabras y frases, con posiciones sobre el texto original"""
import bisect
import re
import unicodedata
from dataclasses import dataclass


def normalizar_busqueda(texto):
    """Ignora mayúsculas y tildes conserva la correspondencia con cada carácter"""
    letras=[];posiciones=[]

    for posicion,caracter in enumerate(texto):
        
        for letra in unicodedata.normalize('NFD',caracter.casefold()):
            
            if unicodedata.category(letra)=='Mn':continue
            
            if letra.isspace():
                
                if letras and letras[-1]==' ':continue
                letra=' '
            
            letras.append(letra);posiciones.append(posicion)
    
    return ''.join(letras),posiciones


@dataclass(frozen=True)
class CoincidenciaAyuda:
    inicio:int
    fin:int
    seccion:str
    inicio_seccion:int
    fragmento:str
    en_titulo:bool


class IndiceAyuda:
    """Indexa una vez el contenido, sin duplicar los enlaces del índice visual"""
    EQUIVALENCIAS=(('timeout','tiempo de espera'),('debug','depuracion'),('throttling','limitacion del servidor'),('access denied','acceso denegado','e_accessdenied'))

    def __init__(self,texto):
        self.texto=texto
        self.normalizado,self.posiciones=normalizar_busqueda(texto)
        self.secciones=[];posicion=0
        
        for linea in texto.splitlines(keepends=True):
            
            titulo=linea.strip()
            
            if titulo.isupper() and any(c.isalpha() for c in titulo):
                
                self.secciones.append((posicion,titulo,posicion+len(linea.rstrip('\r\n'))))
            
            posicion+=len(linea)
        
        self.inicios=[s[0] for s in self.secciones]

    def buscar(self,consulta):
        consulta=normalizar_busqueda(consulta)[0].strip()
        
        if not consulta:return []
        
        terminos={consulta}
        
        for grupo in self.EQUIVALENCIAS:
            
            if consulta in grupo:terminos.update(grupo)
        
        resultados={}
        
        for termino in sorted(terminos):
            
            for hallazgo in re.finditer(re.escape(termino),self.normalizado):
                
                inicio=self.posiciones[hallazgo.start()]
                fin=self.posiciones[hallazgo.end()-1]+1
                
                while fin<len(self.texto) and unicodedata.category(self.texto[fin])=='Mn':fin+=1
                
                numero=max(0,bisect.bisect_right(self.inicios,inicio)-1)
                seccion=self.secciones[numero] if self.secciones else (0,'Documentación',0)
                fragmento=' '.join(self.texto[max(seccion[0],inicio-55):min(len(self.texto),fin+100)].split())
                resultados[inicio,fin]=CoincidenciaAyuda(inicio,fin,seccion[1],seccion[0],fragmento,inicio<seccion[2])
        
        return sorted(resultados.values(),key=lambda r:(not r.en_titulo,r.inicio,r.fin))
