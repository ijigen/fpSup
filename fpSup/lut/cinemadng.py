"""Observed Resolve CinemaDNG menu and separate standard numerical models.

Menu evidence is the user's three screenshots and accompanying description in
projects/lut-sup/validation/20261016-cdng-menu-01. The installed manual's shorter
list is not exhaustive. Screenshots establish labels, not pixel equivalence or
enabled states.

Blackmagic Design (2026-11-18): the model is what Resolve itself does with a
CinemaDNG from a camera that is not Blackmagic's, read from the program
(bmd_gen1/resolve_re/NOTES.md) -- white-balanced sensor RGB with no colour
matrix, and the first-generation Blackmagic Design Film curve, the only Gamma
Resolve offers there (Bei, in its interface).  "Blackmagic Design Extended
Video" does not exist for such a camera and is no longer listed; a saved
setting that names it reads as Film (LEGACY_GAMMAS).  Not checked against a
Resolve export.
"""
from dataclasses import dataclass
from typing import Optional

from color import Space


@dataclass(frozen=True)
class ColorChoice:
    label: str
    gamut: Optional[str]


@dataclass(frozen=True)
class GammaChoice:
    label: str
    curve: Optional[str]


COLOR_SPACES = {
    'aces': ColorChoice('ACES', 'aces-ap0'),
    'adobe-rgb': ColorChoice('Adobe RGB', 'adobe-rgb'),
    'blackmagic-design': ColorChoice('Blackmagic Design', 'fp-sensor'),
    'p3-d60': ColorChoice('P3 D60', 'p3d60'),
    'p3-d65': ColorChoice('P3 D65', 'p3d65'),
    'rec2020': ColorChoice('Rec.2020', '2020'),
    'rec709': ColorChoice('Rec.709', '709'),
    'srgb': ColorChoice('sRGB', '709'),
}
GAMMAS = {
    'adobe-rgb': GammaChoice('Adobe RGB', 'adobe-rgb'),
    'gamma24': GammaChoice('Gamma 2.4', 'gamma24'),
    'gamma26': GammaChoice('Gamma 2.6', 'gamma26'),
    'linear': GammaChoice('Linear', 'linear'),
    'rec709': GammaChoice('Rec.709', 'bt709'),     # the BT.709 OETF: measured against Resolve 2026-11-24 (color.transfer)
    'srgb': GammaChoice('sRGB', 'srgb'),
    'blackmagic-film': GammaChoice('Blackmagic Design Film', 'bmd-film'),
    # 0.1.12test (Bei 2026-12-04): the "Pocket 6K" mode -- DaVinci's Pocket 6K Film Gen 4 at D 8 (bmd_p6k.FILM_C[5]),
    # with the Color matrix "Pocket 6K" (library.MATRICES 'pocket6k': Gen 4 at 5600 K on camera RGB) its only matrix
    'blackmagic-p6k-film-gen4': GammaChoice('Film Gen 4 (Pocket 6K)', 'p6k-film-gen4'),
}
COMMON_GAMMAS = ('adobe-rgb', 'gamma24', 'gamma26', 'linear', 'rec709', 'srgb')
BLACKMAGIC_GAMMAS = ('blackmagic-film', 'blackmagic-p6k-film-gen4')
LEGACY_GAMMAS = {'blackmagic-extended-video': 'blackmagic-film'}   # listed until 2026-11-18; never had a model
# The global Gamma index (LUT.BIN's layers, the asset header, native supported()): 0..5 the common six, 6 Film,
# 7 the retired Extended Video (read as 6; no curve), 8 Film Gen 4 (Pocket 6K, 0.1.12test).
GLOBAL_GAMMAS = (*COMMON_GAMMAS, 'blackmagic-film', None, 'blackmagic-p6k-film-gen4')
P6K_GAMMA = 'blackmagic-p6k-film-gen4'
EVIDENCE = 'projects/lut-sup/validation/20261016-cdng-menu-01/evidence.json'


def gamma_choices(color_space):
    if not isinstance(color_space, str) or color_space not in COLOR_SPACES:
        raise ValueError('select a CinemaDNG color space')
    return BLACKMAGIC_GAMMAS if color_space == 'blackmagic-design' else COMMON_GAMMAS


@dataclass(frozen=True)
class Selection:
    color_space: str
    gamma: str

    def __post_init__(self):
        if self.gamma not in gamma_choices(self.color_space):
            raise ValueError('gamma is not in the selected CinemaDNG color space menu')

    @property
    def numerical_reference_available(self):
        return (COLOR_SPACES[self.color_space].gamut is not None
                and GAMMAS[self.gamma].curve is not None)

    def encoding(self):
        color, gamma = COLOR_SPACES[self.color_space], GAMMAS[self.gamma]
        if not self.numerical_reference_available:
            raise ValueError('Resolve CinemaDNG Rec.709 gamma formula is unverified; BT.709 OETF is not a substitute')
        # No pre-LUT display rendering/clamp. ACES here uses standard AP0/D60;
        # its identification with Resolve's label still needs paired renders.
        return Space('cdng:' + self.color_space + '/' + self.gamma,
                     color.label + ' / ' + gamma.label, color.gamut, gamma.curve)

    def summary(self):
        return dict(color_space=self.color_space, color_space_label=COLOR_SPACES[self.color_space].label,
                    gamma=self.gamma, gamma_label=GAMMAS[self.gamma].label,
                    numerical_reference_available=self.numerical_reference_available,
                    model=('pending; no numerical substitute' if not self.numerical_reference_available
                           else 'camera RGB -> Pocket 6K Gen 4 matrix at 5600 K (Color matrix "Pocket 6K") / Pocket 6K '
                                'Film Gen 4 at D 8 (ISO 320), as DaVinci decodes a Pocket 6K DNG (bmd_p6k); no Resolve DRT'
                                if self.gamma == P6K_GAMMA
                           else 'white-balanced sensor RGB (no colour matrix) / Blackmagic Design Film gen 1, as read '
                                'from Resolve; no Resolve DRT' if self.color_space == 'blackmagic-design'
                           else 'standard primaries/Bradford/transfer; no Resolve DRT'),
                    aces_mapping='AP0/D60 standard reference; Resolve mapping unverified'
                        if self.color_space == 'aces' else None,
                    negative_power_extension='signed; Resolve negative handling unverified',
                    resolve_pixel_match_verified=False, menu_evidence=EVIDENCE)


def catalogue():
    def describe_gamma(key):
        return dict(id=key, label=GAMMAS[key].label,
                    numerical_curve_available=GAMMAS[key].curve is not None)
    return dict(
        color_spaces=[dict(id=key, label=value.label, standard_gamut=value.gamut,
                           gamma_ids=list(gamma_choices(key)),
                           numerical_gamma_ids=[g for g in gamma_choices(key)
                                                if Selection(key, g).numerical_reference_available])
                      for key, value in COLOR_SPACES.items()],
        common_gammas=[describe_gamma(key) for key in COMMON_GAMMAS],
        blackmagic_gammas=[describe_gamma(key) for key in BLACKMAGIC_GAMMAS],
        menu_evidence=EVIDENCE, menu_option_enabled_state_verified=False,
        resolve_pixel_match_verified=False,
        pending_models=['Resolve CinemaDNG Rec.709 gamma'])
