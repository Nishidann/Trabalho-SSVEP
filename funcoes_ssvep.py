"""Funções do trabalho de SSVEP, as mesmas do notebook 04_caracteristicas.

Os notebooks 03, 05 e 06 importam daqui a preparação dos dados e o cálculo das características."""
import numpy as np
import pandas as pd
from scipy.io import loadmat
import mne

mne.set_log_level("ERROR")

FS = 512
FREQS_LUZ = [6, 6.5, 7, 7.5, 8.2, 9.3, 10]


def carregar_epocas(pasta="dados"):
    info = mne.create_info(ch_names=["Oz"], sfreq=FS, ch_types="eeg")
    epocas = {}
    for p in [1, 2, 3, 4]:
        d = loadmat(f"{pasta}/Sub{p}_singletarget.mat")["Data"][0][0]
        freqs = d["TargetFrequency"].ravel()
        manter = freqs != 12
        eeg = d["EEG"].T[manter][:, np.newaxis, :]           # (gravações, 1 canal, amostras)
        codigos = np.round(freqs[manter] * 10).astype(int)
        eventos = np.column_stack([np.arange(len(codigos)) * eeg.shape[2],
                                   np.zeros(len(codigos), int), codigos])
        nomes = {f"{f:g} Hz": c for f, c in zip(freqs[manter], codigos)}
        epocas[p] = mne.EpochsArray(eeg, info, events=eventos, event_id=nomes).filter(l_freq=5, h_freq=40)
    return epocas


TAM = 4 * FS   # 4 segundos = 2048 medições
N_JANELAS = 7


def cortar_janelas(epocas):
    janelas, origem = [], []
    for p, e in epocas.items():
        dados = e.get_data()[:, 0, :] * 1e6   # volts -> microvolts
        rotulos = e.events[:, 2] / 10
        for g in range(len(dados)):
            for j in range(N_JANELAS):
                janelas.append(dados[g, j * TAM:(j + 1) * TAM])
                origem.append({"participante": p, "gravacao": g + 1,
                               "janela": j + 1, "rotulo": rotulos[g]})
    return np.array(janelas), pd.DataFrame(origem)


N_FFT = 10 * FS                               # completa com zeros até 10 s
FREQS_FFT = np.fft.rfftfreq(N_FFT, 1 / FS)    # um ponto a cada 0,1 Hz
FAIXA = (FREQS_FFT >= 5) & (FREQS_FFT <= 40)


def espectro(janelas):
    return np.abs(np.fft.rfft(janelas * np.hanning(janelas.shape[1]), n=N_FFT, axis=1))


def indice(f):
    return np.argmin(np.abs(FREQS_FFT - f))


def snr_estreita(amplitude, f):
    distancia = np.abs(FREQS_FFT - f)
    vizinhas = (distancia >= 0.5) & (distancia <= 1.5)
    return 20 * np.log10(amplitude[:, indice(f)] / amplitude[:, vizinhas].mean(axis=1))


def snr_larga(amplitude, f):
    potencia = amplitude ** 2
    alvo = potencia[:, indice(f)] + potencia[:, indice(2 * f)]
    return 10 * np.log10(alvo / (potencia[:, FAIXA].sum(axis=1) - alvo))


def var(x):
    return np.sum(x ** 2, axis=1) / (x.shape[1] - 1)


def rms(x):
    return np.sqrt(np.mean(x ** 2, axis=1))


def wl(x):
    return np.sum(np.abs(np.diff(x, axis=1)), axis=1)


def zc(x):
    return np.sum(x[:, :-1] * x[:, 1:] < 0, axis=1)


def wamp(x, limiar=1):
    return np.sum(np.abs(np.diff(x, axis=1)) > limiar, axis=1)


def frequencia_mediana(valores):
    acumulado = np.cumsum(valores, axis=1)
    return FREQS_FFT[FAIXA][np.argmax(acumulado >= acumulado[:, -1:] / 2, axis=1)]


def frequencia_media(valores):
    return (valores * FREQS_FFT[FAIXA]).sum(axis=1) / valores.sum(axis=1)


def tabela_caracteristicas(janelas, origem):
    amplitude = espectro(janelas)
    c = {}
    for f in FREQS_LUZ:
        c[f"snr_estreita_{f:g}Hz"] = snr_estreita(amplitude, f)
    for f in FREQS_LUZ:
        c[f"snr_estreita_harm_{f:g}Hz"] = snr_estreita(amplitude, 2 * f)
    for f in FREQS_LUZ:
        c[f"snr_larga_{f:g}Hz"] = snr_larga(amplitude, f)
    for nome, funcao in [("var", var), ("rms", rms), ("wl", wl), ("zc", zc), ("wamp", wamp)]:
        c[nome] = funcao(janelas)
    energia = amplitude[:, FAIXA] ** 2
    c["fmd"] = frequencia_mediana(energia)
    c["fmn"] = frequencia_media(energia)
    c["mmdf"] = frequencia_mediana(amplitude[:, FAIXA])
    c["mmnf"] = frequencia_media(amplitude[:, FAIXA])
    return pd.concat([origem.drop(columns="rotulo"), pd.DataFrame(c), origem[["rotulo"]]], axis=1)


def preparar_tabela(pasta="dados"):
    janelas, origem = cortar_janelas(carregar_epocas(pasta))
    return tabela_caracteristicas(janelas, origem)
