"""
Motor de inferencia difusa tipo Mamdani para priorización clínica en Triaje.
Calibrado a la fisiología de gran altura de la ciudad de El Alto (~4.000 m s. n. m.),
con prevención de dilución del centroide, regla preventiva de presión diastólica
y exclusión automática hacia clasificación manual para pacientes menores de 18 años.
"""

import numpy as np
import skfuzzy as fuzz
from django.utils import timezone


def calcular_edad(fecha_nacimiento, fecha_ref=None):
    """Calcula la edad en años cumplidos respecto a `fecha_ref` (hoy local por defecto)."""
    if not fecha_nacimiento:
        return None
    if fecha_ref is None:
        fecha_ref = timezone.localdate()
    edad = fecha_ref.year - fecha_nacimiento.year
    if (fecha_ref.month, fecha_ref.day) < (fecha_nacimiento.month, fecha_nacimiento.day):
        edad -= 1
    return max(edad, 0)


class MotorDifusoMamdani:
    """
    Servicio singleton-seguro de inferencia difusa Mamdani con universos y curvas
    de pertenencia precomputadas una sola vez para latencia de sub-milisegundo.
    """

    def __init__(self):
        # Universos de discurso
        self.u_pas = np.arange(50.0, 241.0, 1.0)
        self.u_fc = np.arange(30.0, 181.0, 1.0)
        self.u_fr = np.arange(6.0, 40.5, 0.5)
        self.u_temp = np.arange(34.0, 41.55, 0.1)
        self.u_spo2 = np.arange(70.0, 100.5, 0.5)
        self.u_out = np.arange(0.0, 100.1, 0.1)

        # Funciones de pertenencia: Presión Arterial Sistólica (mmHg)
        self.pas_hipo = fuzz.trapmf(self.u_pas, [50.0, 50.0, 82.0, 88.0])
        self.pas_lbaj = fuzz.trimf(self.u_pas, [84.0, 89.0, 94.0])
        self.pas_norm = fuzz.trapmf(self.u_pas, [90.0, 96.0, 134.0, 140.0])
        self.pas_elev = fuzz.trimf(self.u_pas, [136.0, 148.0, 162.0])
        self.pas_cris = fuzz.trapmf(self.u_pas, [155.0, 165.0, 240.0, 240.0])

        # Frecuencia Cardíaca (lpm)
        self.fc_bsev = fuzz.trapmf(self.u_fc, [30.0, 30.0, 46.0, 52.0])
        self.fc_bmod = fuzz.trimf(self.u_fc, [48.0, 55.0, 62.0])
        self.fc_norm = fuzz.trapmf(self.u_fc, [58.0, 64.0, 96.0, 102.0])
        self.fc_emod = fuzz.trimf(self.u_fc, [98.0, 110.0, 125.0])
        self.fc_tsev = fuzz.trapmf(self.u_fc, [120.0, 130.0, 180.0, 180.0])

        # Frecuencia Respiratoria (rpm)
        self.fr_bsev = fuzz.trapmf(self.u_fr, [6.0, 6.0, 8.0, 9.5])
        self.fr_bmod = fuzz.trimf(self.u_fr, [8.5, 9.5, 11.0])
        self.fr_norm = fuzz.trapmf(self.u_fr, [10.0, 12.0, 19.0, 21.0])
        self.fr_emod = fuzz.trimf(self.u_fr, [19.5, 23.0, 27.0])
        self.fr_tsev = fuzz.trapmf(self.u_fr, [25.0, 28.0, 40.0, 40.0])

        # Temperatura Corporal (°C)
        self.t_hipo = fuzz.trapmf(self.u_temp, [34.0, 34.0, 35.5, 36.1])
        self.t_norm = fuzz.trapmf(self.u_temp, [35.8, 36.2, 37.3, 37.7])
        self.t_feb = fuzz.trimf(self.u_temp, [37.3, 37.9, 38.5])
        self.t_alta = fuzz.trapmf(self.u_temp, [38.1, 38.7, 41.5, 41.5])

        # Saturación de Oxígeno SpO2 (%) — calibrada a gran altura (El Alto >= 90% normal)
        self.s_hipo = fuzz.trapmf(self.u_spo2, [70.0, 70.0, 85.5, 88.0])
        self.s_lim = fuzz.trimf(self.u_spo2, [86.0, 88.5, 90.5])
        self.s_norm = fuzz.trapmf(self.u_spo2, [89.0, 90.5, 100.0, 100.0])

        # Variable de salida: Índice de Prioridad Clínica z* en [0, 100]
        self.out_norm = fuzz.trapmf(self.u_out, [0.0, 0.0, 20.0, 35.0])
        self.out_pref = fuzz.trimf(self.u_out, [30.0, 50.0, 70.0])
        self.out_urg = fuzz.trapmf(self.u_out, [65.0, 80.0, 100.0, 100.0])

    def clasificar_signos(
        self,
        presion_sistolica,
        presion_diastolica,
        frecuencia_cardiaca,
        frecuencia_respiratoria,
        temperatura,
        saturacion_oxigeno,
        edad=None,
    ):
        """
        Devuelve el semáforo individual (`verde`, `amarillo`, `rojo` o `neutro` en < 18 años)
        para cada una de las 6 constantes vitales según las curvas Mamdani calibradas a El Alto.
        """
        if edad is not None and int(edad) < 18:
            neutro = {'color': 'neutro', 'etiqueta': 'Evaluación pediátrica'}
            return {
                'pas': dict(neutro),
                'pad': dict(neutro),
                'fc': dict(neutro),
                'fr': dict(neutro),
                'temperatura': dict(neutro),
                'spo2': dict(neutro),
            }

        def _clasif(m_norm, m_lim, m_crit, etq_ok, etq_lim, etq_crit):
            if m_crit > 0.2:
                return {'color': 'rojo', 'etiqueta': etq_crit}
            if m_lim > 0.2:
                return {'color': 'amarillo', 'etiqueta': etq_lim}
            if m_norm >= 0.2:
                return {'color': 'verde', 'etiqueta': etq_ok}
            return {'color': 'amarillo', 'etiqueta': etq_lim}

        pas_c = float(np.clip(float(presion_sistolica), 50.0, 240.0))
        pad = float(presion_diastolica)
        fc_c = float(np.clip(float(frecuencia_cardiaca), 30.0, 180.0))
        fr_c = float(np.clip(float(frecuencia_respiratoria), 6.0, 40.0))
        temp_c = float(np.clip(float(temperatura), 34.0, 41.5))
        spo2_c = float(np.clip(float(saturacion_oxigeno), 70.0, 100.0))

        m_pas_hipo = float(fuzz.interp_membership(self.u_pas, self.pas_hipo, pas_c))
        m_pas_lbaj = float(fuzz.interp_membership(self.u_pas, self.pas_lbaj, pas_c))
        m_pas_norm = float(fuzz.interp_membership(self.u_pas, self.pas_norm, pas_c))
        m_pas_elev = float(fuzz.interp_membership(self.u_pas, self.pas_elev, pas_c))
        m_pas_cris = float(fuzz.interp_membership(self.u_pas, self.pas_cris, pas_c))

        if pad < 50.0:
            estado_pad = {'color': 'rojo', 'etiqueta': 'PAD crítica baja'}
        elif pad >= 110.0:
            estado_pad = {'color': 'rojo', 'etiqueta': 'PAD crítica alta'}
        elif pad < 60.0:
            estado_pad = {'color': 'amarillo', 'etiqueta': 'PAD baja (<60)'}
        elif pad >= 90.0:
            estado_pad = {'color': 'amarillo', 'etiqueta': 'PAD alta (≥90)'}
        else:
            estado_pad = {'color': 'verde', 'etiqueta': 'Normal'}

        m_fc_bsev = float(fuzz.interp_membership(self.u_fc, self.fc_bsev, fc_c))
        m_fc_bmod = float(fuzz.interp_membership(self.u_fc, self.fc_bmod, fc_c))
        m_fc_norm = float(fuzz.interp_membership(self.u_fc, self.fc_norm, fc_c))
        m_fc_emod = float(fuzz.interp_membership(self.u_fc, self.fc_emod, fc_c))
        m_fc_tsev = float(fuzz.interp_membership(self.u_fc, self.fc_tsev, fc_c))

        m_fr_bsev = float(fuzz.interp_membership(self.u_fr, self.fr_bsev, fr_c))
        m_fr_bmod = float(fuzz.interp_membership(self.u_fr, self.fr_bmod, fr_c))
        m_fr_norm = float(fuzz.interp_membership(self.u_fr, self.fr_norm, fr_c))
        m_fr_emod = float(fuzz.interp_membership(self.u_fr, self.fr_emod, fr_c))
        m_fr_tsev = float(fuzz.interp_membership(self.u_fr, self.fr_tsev, fr_c))

        m_t_hipo = float(fuzz.interp_membership(self.u_temp, self.t_hipo, temp_c))
        m_t_norm = float(fuzz.interp_membership(self.u_temp, self.t_norm, temp_c))
        m_t_feb = float(fuzz.interp_membership(self.u_temp, self.t_feb, temp_c))
        m_t_alta = float(fuzz.interp_membership(self.u_temp, self.t_alta, temp_c))

        m_s_hipo = float(fuzz.interp_membership(self.u_spo2, self.s_hipo, spo2_c))
        m_s_lim = float(fuzz.interp_membership(self.u_spo2, self.s_lim, spo2_c))
        m_s_norm = float(fuzz.interp_membership(self.u_spo2, self.s_norm, spo2_c))

        return {
            'pas': _clasif(
                m_pas_norm, max(m_pas_lbaj, m_pas_elev), max(m_pas_hipo, m_pas_cris),
                'Normal', 'Límite', 'Hipotensión' if m_pas_hipo >= m_pas_cris else 'Crisis HTA',
            ),
            'pad': estado_pad,
            'fc': _clasif(
                m_fc_norm, max(m_fc_bmod, m_fc_emod), max(m_fc_bsev, m_fc_tsev),
                'Normal', 'Alterada', 'Bradicardia' if m_fc_bsev >= m_fc_tsev else 'Taquicardia',
            ),
            'fr': _clasif(
                m_fr_norm, max(m_fr_bmod, m_fr_emod), max(m_fr_bsev, m_fr_tsev),
                'Normal', 'Límite', 'Bradipnea' if m_fr_bsev >= m_fr_tsev else 'Taquipnea',
            ),
            'temperatura': _clasif(
                m_t_norm, m_t_feb, max(m_t_hipo, m_t_alta),
                'Normal', 'Febrícula', 'Hipotermia' if m_t_hipo >= m_t_alta else 'Fiebre alta',
            ),
            'spo2': _clasif(
                m_s_norm, m_s_lim, m_s_hipo,
                'Normal (altura)', 'Límite altura', 'Hipoxemia',
            ),
        }

    def evaluar(
        self,
        presion_sistolica,
        presion_diastolica,
        frecuencia_cardiaca,
        frecuencia_respiratoria,
        temperatura,
        saturacion_oxigeno,
        edad=None,
    ):
        """
        Evalúa las constantes vitales del paciente.
        Si `edad` es menor a 18 años, omite el motor difuso y requiere clasificación manual.
        """
        pas = float(presion_sistolica)
        pad = float(presion_diastolica)
        fc = float(frecuencia_cardiaca)
        fr = float(frecuencia_respiratoria)
        temp = float(temperatura)
        spo2 = float(saturacion_oxigeno)

        if edad is not None and int(edad) < 18:
            return {
                'es_menor_edad': True,
                'prioridad_manual': True,
                'requiere_seleccion_manual': True,
                'puntaje_difuso': None,
                'nivel_prioridad': None,
                'nivel_sugerido_motor': None,
                'alerta_diastolica': False,
                'activaciones': None,
                'estado_signos': self.clasificar_signos(pas, pad, fc, fr, temp, spo2, edad=edad),
                'detalle_alertas': [
                    'Paciente menor de 18 años: el motor difuso adulto no aplica. Seleccione la prioridad manualmente según criterio pediátrico.'
                ],
            }

        # Recorte a universos de discurso
        pas_c = float(np.clip(pas, 50.0, 240.0))
        fc_c = float(np.clip(fc, 30.0, 180.0))
        fr_c = float(np.clip(fr, 6.0, 40.0))
        temp_c = float(np.clip(temp, 34.0, 41.5))
        spo2_c = float(np.clip(spo2, 70.0, 100.0))

        # 1. Fusificación
        m_pas_hipo = float(fuzz.interp_membership(self.u_pas, self.pas_hipo, pas_c))
        m_pas_lbaj = float(fuzz.interp_membership(self.u_pas, self.pas_lbaj, pas_c))
        m_pas_norm = float(fuzz.interp_membership(self.u_pas, self.pas_norm, pas_c))
        m_pas_elev = float(fuzz.interp_membership(self.u_pas, self.pas_elev, pas_c))
        m_pas_cris = float(fuzz.interp_membership(self.u_pas, self.pas_cris, pas_c))

        m_fc_bsev = float(fuzz.interp_membership(self.u_fc, self.fc_bsev, fc_c))
        m_fc_bmod = float(fuzz.interp_membership(self.u_fc, self.fc_bmod, fc_c))
        m_fc_norm = float(fuzz.interp_membership(self.u_fc, self.fc_norm, fc_c))
        m_fc_emod = float(fuzz.interp_membership(self.u_fc, self.fc_emod, fc_c))
        m_fc_tsev = float(fuzz.interp_membership(self.u_fc, self.fc_tsev, fc_c))

        m_fr_bsev = float(fuzz.interp_membership(self.u_fr, self.fr_bsev, fr_c))
        m_fr_bmod = float(fuzz.interp_membership(self.u_fr, self.fr_bmod, fr_c))
        m_fr_norm = float(fuzz.interp_membership(self.u_fr, self.fr_norm, fr_c))
        m_fr_emod = float(fuzz.interp_membership(self.u_fr, self.fr_emod, fr_c))
        m_fr_tsev = float(fuzz.interp_membership(self.u_fr, self.fr_tsev, fr_c))

        m_t_hipo = float(fuzz.interp_membership(self.u_temp, self.t_hipo, temp_c))
        m_t_norm = float(fuzz.interp_membership(self.u_temp, self.t_norm, temp_c))
        m_t_feb = float(fuzz.interp_membership(self.u_temp, self.t_feb, temp_c))
        m_t_alta = float(fuzz.interp_membership(self.u_temp, self.t_alta, temp_c))

        m_s_hipo = float(fuzz.interp_membership(self.u_spo2, self.s_hipo, spo2_c))
        m_s_lim = float(fuzz.interp_membership(self.u_spo2, self.s_lim, spo2_c))
        m_s_norm = float(fuzz.interp_membership(self.u_spo2, self.s_norm, spo2_c))

        # 2. Evaluación de reglas SI-ENTONCES con prevención de dilución del centroide
        w_urg = max(
            m_pas_hipo, m_pas_cris,
            m_fc_bsev, m_fc_tsev,
            m_fr_bsev, m_fr_tsev,
            m_t_hipo, m_t_alta,
            m_s_hipo,
        )
        w_pref_raw = max(
            m_pas_lbaj, m_pas_elev,
            m_fc_bmod, m_fc_emod,
            m_fr_bmod, m_fr_emod,
            m_t_feb, m_s_lim,
        )
        w_pref = min(1.0 - w_urg, w_pref_raw)
        w_norm = min(m_pas_norm, m_fc_norm, m_fr_norm, m_t_norm, m_s_norm)

        # 3. Agregación (MAX) e implicación (MIN) + defusificación por centroide
        agg = np.fmax(
            np.fmin(w_norm, self.out_norm),
            np.fmax(
                np.fmin(w_pref, self.out_pref),
                np.fmin(w_urg, self.out_urg),
            ),
        )
        z_star = float(fuzz.defuzz(self.u_out, agg, 'centroid')) if np.any(agg > 0) else 50.0
        z_rounded = round(z_star, 2)

        if z_rounded > 65.0:
            nivel = 'URGENTE'
        elif z_rounded > 35.0:
            nivel = 'PREFERENTE'
        else:
            nivel = 'NORMAL'

        # 4. Regla preventiva de presión diastólica aislada (< 60 o >= 90 mmHg)
        alerta_diastolica = (pad < 60.0) or (pad >= 90.0)
        if alerta_diastolica and nivel == 'NORMAL':
            nivel = 'PREFERENTE'

        detalle_alertas = []
        if m_pas_hipo > 0.2:
            detalle_alertas.append(f'Presión sistólica baja ({int(round(pas))} mmHg): posible hipotensión.')
        elif m_pas_cris > 0.2:
            detalle_alertas.append(f'Presión sistólica elevada crítica ({int(round(pas))} mmHg): riesgo hipertensivo.')
        elif m_pas_lbaj > 0.2 or m_pas_elev > 0.2:
            detalle_alertas.append(f'Presión sistólica en rango límite ({int(round(pas))} mmHg).')

        if pad < 60.0:
            detalle_alertas.append(f'Alerta diastólica: PAD baja ({int(round(pad))} mmHg < 60).')
        elif pad >= 90.0:
            detalle_alertas.append(f'Alerta diastólica: PAD alta ({int(round(pad))} mmHg >= 90).')

        if m_fc_bsev > 0.2:
            detalle_alertas.append(f'Frecuencia cardíaca críticamente baja ({int(round(fc))} lpm).')
        elif m_fc_tsev > 0.2:
            detalle_alertas.append(f'Taquicardia severa ({int(round(fc))} lpm).')
        elif m_fc_bmod > 0.2 or m_fc_emod > 0.2:
            detalle_alertas.append(f'Frecuencia cardíaca moderadamente alterada ({int(round(fc))} lpm).')

        if m_fr_bsev > 0.2:
            detalle_alertas.append(f'Bradipnea severa ({fr:g} rpm).')
        elif m_fr_tsev > 0.2:
            detalle_alertas.append(f'Taquipnea severa ({fr:g} rpm).')
        elif m_fr_bmod > 0.2 or m_fr_emod > 0.2:
            detalle_alertas.append(f'Frecuencia respiratoria en zona límite ({fr:g} rpm).')

        if m_t_hipo > 0.2:
            detalle_alertas.append(f'Hipotermia detectada ({temp:.1f} °C).')
        elif m_t_alta > 0.2:
            detalle_alertas.append(f'Fiebre alta ({temp:.1f} °C).')
        elif m_t_feb > 0.2:
            detalle_alertas.append(f'Febrícula ({temp:.1f} °C).')

        if m_s_hipo > 0.2:
            detalle_alertas.append(f'Hipoxemia ({int(round(spo2))}% SpO2): bajo umbral de altura.')
        elif m_s_lim > 0.2:
            detalle_alertas.append(f'SpO2 en zona límite para El Alto ({int(round(spo2))}%).')

        return {
            'es_menor_edad': False,
            'prioridad_manual': False,
            'requiere_seleccion_manual': False,
            'puntaje_difuso': z_rounded,
            'nivel_prioridad': nivel,
            'nivel_sugerido_motor': nivel,
            'alerta_diastolica': alerta_diastolica,
            'activaciones': {
                'urgente': round(w_urg, 3),
                'preferente': round(w_pref, 3),
                'normal': round(w_norm, 3),
            },
            'estado_signos': self.clasificar_signos(pas, pad, fc, fr, temp, spo2, edad=edad),
            'detalle_alertas': detalle_alertas,
        }


motor_mamdani = MotorDifusoMamdani()
