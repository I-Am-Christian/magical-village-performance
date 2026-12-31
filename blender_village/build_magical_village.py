"""Build the Floating Isle in Blender 5.3.1. Units are metres, north is +Y."""
from bisect import bisect_left, bisect_right
from functools import lru_cache
from pathlib import Path
import sys
from math import atan2, cos, sin, pi, tau, radians, sqrt
from random import Random

import numpy as np
import bpy
from mathutils.bvhtree import BVHTree
from mathutils import Vector as V, noise as terrain

ROOT = Path(__file__).resolve().parent
SEA = -14
rng = Random(817)
rand = rng.uniform
scene = bpy.context.scene


def configure():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    global scene
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    try:
        prefs.compute_device_type = 'METAL'
        prefs.refresh_devices()
        for device in prefs.devices:
            device.use = device.type == 'METAL'
            if device.use:
                scene.cycles.device = 'GPU'
    except (TypeError, RuntimeError):
        pass
    scene.cycles.samples = 256
    scene.cycles.adaptive_threshold = .01
    scene.cycles.use_denoising = True
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = .5
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 4
    scene.cycles.volume_bounces = 2
    scene.cycles.sample_clamp_indirect = 6
    scene.render.resolution_x, scene.render.resolution_y = 3840, 1632
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'AgX'
    # Blender's stock AgX configuration labels the middle look Base Contrast.
    scene.view_settings.look = 'AgX - Base Contrast'
    scene.view_settings.exposure = -.46
    scene.frame_start, scene.frame_end, scene.render.fps = 1, 240, 24


def node(tree, kind, x, y):
    n = tree.nodes.new('ShaderNode' + kind)
    n.location = x, y
    return n


def material(name, color, rough=.65, texture=None, glow=0, leaf=False):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1)
    tree = m.node_tree
    shader = tree.nodes.get('Principled BSDF')
    p = shader.inputs
    p['Base Color'].default_value = m.diffuse_color
    p['Roughness'].default_value = rough
    if glow:
        p['Emission Color'].default_value = m.diffuse_color
        p['Emission Strength'].default_value = glow
    if texture:
        scale, depth = texture
        noise = node(tree, 'TexNoise', -1000, 150)
        noise.inputs['Scale'].default_value = scale
        noise.inputs['Detail'].default_value = 2.6
        coords = node(tree, 'TexCoord', -1250, 100)
        source = coords.outputs['Object']
        if name in ('Chestnut','Smoke darkened beams','Oxide red cedar'):
            grain = node(tree,'Attribute',-1450,300)
            grain.attribute_name = 'grain'
            source = grain.outputs['Vector']
        if name in ('Furrowed oak','Chestnut','Smoke darkened beams','Oxide red cedar') or name.startswith('Basalt'):
            stretch = node(tree,'VectorMath',-1160,320)
            stretch.operation = 'MULTIPLY'
            stretch.inputs[1].default_value = ((1.25,1.25,.095) if name=='Furrowed oak'
                                               else (1.8,1.8,.46) if name.startswith('Basalt') else (.019,4.16,4.16))
            tree.links.new(source,stretch.inputs[0])
            source = stretch.outputs[0]
            noise.inputs['Distortion'].default_value = .16 if name in ('Chestnut','Smoke darkened beams','Oxide red cedar') else .38
        if name.startswith('Basalt') or name in ('Deep slate','Weathered copper tiles','Sandstone','Chestnut','Smoke darkened beams','Furrowed oak','Fired clay','Sienna','Sun baked clay'):
            wear = node(tree,'TexNoise',-1000,610)
            wear.inputs['Scale'].default_value = .64 if name.startswith('Basalt') else 2.2
            wear.inputs['Detail'].default_value = 2
            tree.links.new(coords.outputs['Object'],wear.inputs[0])
            sheen = node(tree,'MapRange',-650,610)
            sheen.inputs['From Min'].default_value = .29
            sheen.inputs['From Max'].default_value = .71
            sheen.inputs['To Min'].default_value = rough-.26
            sheen.inputs['To Max'].default_value = rough+.19
            tree.links.new(wear.outputs[0],sheen.inputs[0])
            tree.links.new(sheen.outputs[0],p['Roughness'])
        if name in ('Glacial lace','Jade strait'):
            if name=='Glacial lace':
                stretch = node(tree,'VectorMath',-1420,-140)
                stretch.operation = 'MULTIPLY'
                stretch.inputs[1].default_value = (1,1,0)
                # Negative flight time makes the noise descend with gravity.
                height = node(tree,'SeparateXYZ',-2210,-460)
                tree.links.new(source,height.inputs[0])
                fall = node(tree,'Math',-2010,-460)
                fall.operation = 'SUBTRACT'
                fall.inputs[0].default_value = .26
                tree.links.new(height.outputs['Z'],fall.inputs[1])
                root = node(tree,'Math',-1820,-460)
                root.operation = 'SQRT'
                tree.links.new(fall.outputs[0],root.inputs[0])
                uv = node(tree,'CombineXYZ',-1630,-460)
                tree.links.new(root.outputs[0],uv.inputs['Z'])
                stretch.operation = 'MULTIPLY_ADD'
                tree.links.new(uv.outputs[0],stretch.inputs[2])
                tree.links.new(source,stretch.inputs[0])
                source = stretch.outputs[0]
            flow = node(tree,'VectorMath',-1190,-140)
            flow.name = 'Surface flow'
            flow.operation = 'ADD'
            axis = 2 if name=='Glacial lace' else 1
            flow.inputs[1].driver_add('default_value',axis).driver.expression = '-frame*.093' if axis==2 else '-frame*.037'
            if axis==1:
                flow.inputs[1].driver_add('default_value',0).driver.expression = '-frame*.012'
            tree.links.new(source,flow.inputs[0])
            source = flow.outputs[0]
        tree.links.new(source, noise.inputs['Vector'])
        mix = node(tree, 'Mix', -680, 320)
        mix.data_type = 'RGBA'
        for i, k in ([(6,.39),(7,1.46)] if name in ('Chestnut','Sandstone','Fired clay','Sienna','Sun baked clay') else [(6,.65),(7,1.35)]):
            mix.inputs[i].default_value = (*(c*k for c in color), 1)
        relief = noise.outputs[0]
        if name in ('Furrowed oak','Chestnut','Smoke darkened beams','Oxide red cedar'):
            fissures = node(tree,'ValToRGB',-835,-120)
            dark,lit = fissures.color_ramp.elements
            dark.position,lit.position = (.478,.513) if name=='Furrowed oak' else (.417,.477) if name=='Oxide red cedar' else (.391,.489)
            tree.links.new(relief,fissures.inputs[0])
            relief = fissures.outputs[0]
        if name=='Cut timber':
            rings = node(tree,'TexWave',-920,-380)
            rings.wave_type = 'RINGS'
            rings.rings_direction = 'X'
            rings.inputs['Scale'].default_value = 11
            rings.inputs['Distortion'].default_value = 5.2
            mix.inputs[7].default_value = (.32,.223,.148,1)
            grain = node(tree,'Attribute',-1180,-380)
            grain.attribute_name = 'grain'
            tree.links.new(grain.outputs['Vector'],rings.inputs['Vector'])
            # Checks radiate across the rings in the beam's local end plane.
            yz = node(tree,'SeparateXYZ',-940,-610)
            tree.links.new(grain.outputs['Vector'],yz.inputs[0])
            angle = node(tree,'Math',-730,-610)
            angle.operation = 'ARCTAN2'
            tree.links.new(yz.outputs['Y'],angle.inputs[0])
            tree.links.new(yz.outputs['Z'],angle.inputs[1])
            checks = node(tree,'TexNoise',-530,-610)
            checks.noise_dimensions = '1D'
            checks.inputs['Scale'].default_value = 4
            tree.links.new(angle.outputs[0],checks.inputs['W'])
            split = node(tree,'MapRange',-330,-610)
            split.inputs['From Min'].default_value = .24
            split.inputs['From Max'].default_value = .29
            tree.links.new(checks.outputs[0],split.inputs[0])
            checked = node(tree,'Math',-110,-610)
            checked.operation = 'MULTIPLY'
            tree.links.new(split.outputs[0],checked.inputs[0])
            tree.links.new(rings.outputs['Fac'],checked.inputs[1])
            relief = checked.outputs[0]
            mix.inputs[6].default_value = (.054,.025,.012,1)
        if name in ('Backlit linen','Faded sailcloth'):
            weave = node(tree,'TexChecker',-840,-320)
            weave.inputs['Scale'].default_value = 57 if name=='Backlit linen' else 32
            tree.links.new(source,weave.inputs[0])
            threads = node(tree,'Math',-650,-310)
            threads.operation = 'MULTIPLY_ADD'
            threads.inputs[1].default_value = .19
            tree.links.new(weave.outputs['Fac'],threads.inputs[0])
            tree.links.new(relief,threads.inputs[2])
            relief = threads.outputs[0]
            p['Sheen Weight'].default_value = .34
        if name=='Sandstone':
            block = node(tree,'NewGeometry',-1100,-250)
            variation = node(tree,'Math',-850,-250)
            variation.operation = 'MULTIPLY_ADD'
            variation.inputs[1].default_value = .82
            tree.links.new(block.outputs['Random Per Island'],variation.inputs[0])
            edge = node(tree,'Math',-710,-230)
            edge.operation = 'MULTIPLY_ADD'
            tree.links.new(block.outputs['Pointiness'],edge.inputs[0])
            edge.inputs[1].default_value = 2.4
            edge.inputs[2].default_value = -1.2
            tree.links.new(edge.outputs[0],variation.inputs[2])
            tree.links.new(variation.outputs[0],mix.inputs[0])
        else:
            tree.links.new(relief, mix.inputs[0])
        tree.links.new(mix.outputs[2], p['Base Color'])
        bump = node(tree, 'Bump', -630, -80)
        bump.inputs['Distance'].default_value = depth
        tree.links.new(relief, bump.inputs['Height'])
        tree.links.new(bump.outputs[0], p['Normal'])
        if name in ('Backlit linen','Chestnut','Smoke darkened beams','Oxide red cedar','Furrowed oak','Honey limewash','Sandstone','Oxidized bronze','Weathered copper tiles','Fired clay','Sienna','Sun baked clay') or name.startswith('Basalt'):
            # Patchy lichen, patina and rain streaks share the underlying relief.
            stain = node(tree,'TexNoise',-990,900)
            streak = node(tree,'VectorMath',-1200,900)
            streak.operation = 'MULTIPLY'
            streak.inputs[1].default_value = (1.85,1.85,.19) if name in ('Chestnut','Smoke darkened beams','Oxide red cedar','Honey limewash','Sandstone','Oxidized bronze','Weathered copper tiles','Fired clay','Sienna','Sun baked clay') else (2.21,2.21,.105) if name.startswith('Basalt') else (1,1,1.4)
            if name=='Oxidized bronze':
                streak.inputs[1].default_value = (4.12,3.61,.38)
                stain.inputs['Distortion'].default_value = .83
            if name in ('Chestnut','Smoke darkened beams','Oxide red cedar'):
                streak.inputs[1].default_value = (3.76,3.76,.11)
            if name=='Sandstone':
                streak.inputs[1].default_value = (2.34,1.71,.14)
            tree.links.new(coords.outputs['Object'],streak.inputs[0])
            tree.links.new(streak.outputs[0],stain.inputs[0])
            stain.inputs['Scale'].default_value = .76 if name in ('Honey limewash','Oxide red cedar','Oxidized bronze','Chestnut') else 1.7
            stain.inputs['Detail'].default_value = 5
            if name in ('Fired clay','Sienna','Sun baked clay','Weathered copper tiles'):
                streak.inputs[1].default_value = (1.4,1.4,.21)
                stain.inputs['Scale'].default_value = .71
            elif name=='Backlit linen':
                stain.inputs['Scale'].default_value = .89
            mask = node(tree,'MapRange',-730,900)
            mask.inputs['From Min'].default_value = .491 if name=='Furrowed oak' else .412 if name=='Oxidized bronze' else .48
            mask.inputs['From Max'].default_value = .61 if name in (
                'Oxidized bronze','Chestnut','Smoke darkened beams','Oxide red cedar',
                'Fired clay','Sienna','Sun baked clay','Weathered copper tiles') else .72
            tree.links.new(stain.outputs[0],mask.inputs[0])
            coat = node(tree,'MixRGB',-340,670)
            coat.inputs[2].default_value = {'Furrowed oak':(.302,.362,.197,1),
                'Chestnut':(.072,.047,.032,1),'Smoke darkened beams':(.029,.021,.018,1),
                'Oxide red cedar':(.031,.016,.013,1),'Oxidized bronze':(.041,.249,.194,1),'Honey limewash':(.092,.072,.057,1),
                'Backlit linen':(.19,.123,.064,1),'Sandstone':(.038,.036,.031,1),'Weathered copper tiles':(.053,.069,.057,1),
                'Fired clay':(.092,.049,.031,1),'Sienna':(.064,.032,.023,1),'Sun baked clay':(.132,.066,.039,1)}.get(name,(.067,.108,.035,1))
            if name in ('Chestnut','Smoke darkened beams','Oxide red cedar','Honey limewash','Sandstone','Fired clay','Sienna','Sun baked clay'):
                # Break the vertical staining into local runoff paths.
                rain = node(tree,'TexNoise',-1000,1430)
                rain.inputs['Scale'].default_value = .31
                tree.links.new(coords.outputs['Object'],rain.inputs[0])
                paths = node(tree,'MapRange',-740,1430)
                paths.inputs['From Min'].default_value = .39
                paths.inputs['From Max'].default_value = .56
                tree.links.new(rain.outputs[0],paths.inputs[0])
                streaks = node(tree,'Math',-560,810)
                streaks.operation = 'MULTIPLY'
                tree.links.new(mask.outputs[0],streaks.inputs[0])
                tree.links.new(paths.outputs[0],streaks.inputs[1])
                mask = streaks
            tree.links.new(mask.outputs[0],coat.inputs[0])
            tree.links.new(mix.outputs[2],coat.inputs[1])
            tree.links.new(coat.outputs[0],p['Base Color'])
            if name in ('Chestnut','Smoke darkened beams','Oxide red cedar','Sandstone','Honey limewash','Furrowed oak','Oxidized bronze'):
                # Concave joints retain runoff and shaded bark supports lichen.
                geometry = node(tree,'NewGeometry',-1030,1170)
                damp = node(tree,'MapRange',-780,1170)
                damp.inputs['From Min'].default_value = .443 if name in ('Chestnut','Smoke darkened beams','Oxide red cedar') else .39
                damp.inputs['From Max'].default_value = .515
                damp.inputs['To Min'].default_value = .95
                damp.inputs['To Max'].default_value = .04
                tree.links.new(geometry.outputs['Pointiness'],damp.inputs[0])
                pooling = node(tree,'Math',-540,1170)
                pooling.operation = 'MULTIPLY' if name=='Furrowed oak' else 'MAXIMUM'
                tree.links.new(damp.outputs[0],pooling.inputs[0])
                tree.links.new(mask.outputs[0],pooling.inputs[1])
                if name in ('Sandstone','Oxidized bronze','Oxide red cedar','Honey limewash','Chestnut'):
                    # Upward faces gather rain while sheltered undersides dry slowly at joints.
                    slope = node(tree,'SeparateXYZ',-1040,2030)
                    tree.links.new(geometry.outputs['Normal'],slope.inputs[0])
                    rain = node(tree,'MapRange',-820,2030)
                    rain.inputs['From Min'].default_value = -.7
                    rain.inputs['To Min'].default_value = .14
                    tree.links.new(slope.outputs['Z'],rain.inputs[0])
                    exposure = node(tree,'Math',-550,2030)
                    exposure.operation = 'MULTIPLY'
                    tree.links.new(mask.outputs[0],exposure.inputs[0])
                    tree.links.new(rain.outputs[0],exposure.inputs[1])
                    tree.links.new(exposure.outputs[0],pooling.inputs[1])
                if name=='Furrowed oak':
                    # Runoff retained in deep furrows feeds lichen near the roots.
                    height = node(tree,'SeparateXYZ',-1160,1660)
                    tree.links.new(geometry.outputs['Position'],height.inputs[0])
                    humidity = node(tree,'MapRange',-900,1660)
                    humidity.inputs['From Max'].default_value = 12
                    humidity.inputs['To Min'].default_value = .77
                    humidity.inputs['To Max'].default_value = .06
                    tree.links.new(height.outputs['Z'],humidity.inputs[0])
                    retained = node(tree,'Math',-660,1660)
                    retained.operation = 'MAXIMUM'
                    tree.links.new(humidity.outputs[0],retained.inputs[0])
                    tree.links.new(damp.outputs[0],retained.inputs[1])
                    tree.links.new(retained.outputs[0],pooling.inputs[0])
                if name in ('Sandstone','Oxidized bronze','Honey limewash','Chestnut','Smoke darkened beams','Oxide red cedar'):
                    joints = node(tree,'AmbientOcclusion',-880,1640)
                    joints.samples = 2
                    joints.inputs['Distance'].default_value = .52 if name=='Sandstone' else .26 if name=='Honey limewash' else .22 if name=='Oxidized bronze' else .136
                    dirt = node(tree,'Math',-620,1640)
                    dirt.operation = 'SUBTRACT'
                    dirt.inputs[0].default_value = 1
                    tree.links.new(joints.outputs['AO'],dirt.inputs[1])
                    contact = node(tree,'Math',-410,1640)
                    contact.operation = 'MAXIMUM'
                    tree.links.new(dirt.outputs[0],contact.inputs[0])
                    tree.links.new(pooling.outputs[0],contact.inputs[1])
                    pooling = contact
                tree.links.new(pooling.outputs[0],coat.inputs[0])
            if name in ('Sandstone','Oxidized bronze','Oxide red cedar','Chestnut','Smoke darkened beams'):
                film = node(tree,'MapRange',-130,1080)
                dry_rough,wet_rough = {'Oxidized bronze':(.35,.81),'Sandstone':(.91,.58),
                                       'Oxide red cedar':(.65,.31)}.get(name,(.79,.42))
                film.inputs['To Min'].default_value = dry_rough
                film.inputs['To Max'].default_value = wet_rough
                tree.links.new(pooling.outputs[0],film.inputs[0])
                tree.links.new(film.outputs[0],p['Roughness'])
            if name in ('Chestnut','Oxide red cedar'):
                # Exposed boards silver in broad patches outside the wet joints.
                dry = node(tree,'Math',-130,1360)
                dry.operation = 'SUBTRACT'
                dry.use_clamp = True
                tree.links.new(paths.outputs[0],dry.inputs[0])
                tree.links.new(pooling.outputs[0],dry.inputs[1])
                silver = node(tree,'MixRGB',90,1290)
                silver.inputs[2].default_value = (.31,.262,.204,1) if name=='Chestnut' else (.248,.149,.103,1)
                sunward = node(tree,'Math',70,1490)
                sunward.operation = 'MULTIPLY'
                tree.links.new(dry.outputs[0],sunward.inputs[0])
                tree.links.new(rain.outputs[0],sunward.inputs[1])
                tree.links.new(sunward.outputs[0],silver.inputs[0])
                tree.links.new(coat.outputs[0],silver.inputs[1])
                tree.links.new(silver.outputs[0],p['Base Color'])
            if name=='Oxidized bronze':
                patina = node(tree,'MapRange',-370,1010)
                patina.inputs['To Min'].default_value = .95
                patina.inputs['To Max'].default_value = .06
                tree.links.new(pooling.outputs[0],patina.inputs[0])
                tree.links.new(patina.outputs[0],p['Metallic'])
            if name=='Basalt intertidal':
                wash = node(tree,'SeparateXYZ',-920,1210)
                tree.links.new(coords.outputs['Object'],wash.inputs[0])
                waterline = node(tree,'Math',-660,1210)
                waterline.operation = 'MULTIPLY_ADD'
                waterline.inputs[1].default_value = .72
                tree.links.new(stain.outputs[0],waterline.inputs[0])
                tree.links.new(wash.outputs['Z'],waterline.inputs[2])
                dry = node(tree,'MapRange',-410,1210)
                dry.inputs['From Min'].default_value = SEA+.32
                dry.inputs['From Max'].default_value = SEA+1.72
                dry.inputs['To Min'].default_value = .13
                dry.inputs['To Max'].default_value = .57
                tree.links.new(waterline.outputs[0],dry.inputs[0])
                tree.links.new(dry.outputs[0],p['Roughness'])
            if name.startswith('Basalt'):
                geo = node(tree,'NewGeometry',-1400,1550)
                up = node(tree,'SeparateXYZ',-1170,1550)
                tree.links.new(geo.outputs['Normal'],up.inputs[0])
                # Concave seams collect moisture. Upward ledges retain moss.
                cavity = node(tree,'MapRange',-930,1550)
                cavity.inputs['From Min'].default_value = .44
                cavity.inputs['From Max'].default_value = .53
                cavity.inputs['To Min'].default_value = 1
                cavity.inputs['To Max'].default_value = .08
                tree.links.new(geo.outputs['Pointiness'],cavity.inputs[0])
                growth = node(tree,'Math',-680,1510)
                growth.operation = 'MULTIPLY_ADD'
                growth.inputs[1].default_value = .83
                growth.use_clamp = True
                tree.links.new(up.outputs['Z'],growth.inputs[0])
                runoff = node(tree,'Math',-920,1780)
                runoff.operation = 'MULTIPLY_ADD'
                runoff.use_clamp = True
                runoff.inputs[1].default_value = .89
                tree.links.new(mask.outputs[0],runoff.inputs[0])
                tree.links.new(cavity.outputs[0],runoff.inputs[2])
                tree.links.new(cavity.outputs[0],growth.inputs[2])
                if name!='Basalt intertidal':
                    altitude = node(tree,'SeparateXYZ',-1150,2020)
                    tree.links.new(geo.outputs['Position'],altitude.inputs[0])
                    underside = node(tree,'MapRange',-910,2050)
                    underside.interpolation_type = 'SMOOTHSTEP'
                    underside.inputs['From Min'].default_value = -8
                    underside.inputs['From Max'].default_value = -1
                    underside.inputs['To Min'].default_value = .61
                    underside.inputs['To Max'].default_value = 0
                    tree.links.new(altitude.outputs['Z'],underside.inputs[0])
                    wetness = node(tree,'Math',-670,1940)
                    wetness.operation = 'MAXIMUM'
                    tree.links.new(runoff.outputs[0],wetness.inputs[0])
                    tree.links.new(underside.outputs[0],wetness.inputs[1])
                    runoff = wetness
                patch = node(tree,'Math',-440,1500)
                patch.operation = 'MULTIPLY'
                tree.links.new(growth.outputs[0],patch.inputs[0])
                tree.links.new(mask.outputs[0],patch.inputs[1])
                tree.links.new(patch.outputs[0],coat.inputs[0])
                moisture = node(tree,'Math',-160,1550)
                moisture.operation = 'MULTIPLY_ADD'
                moisture.inputs[1].default_value = -.143 if name=='Basalt intertidal' else -.53
                tree.links.new(runoff.outputs[0],moisture.inputs[0])
                tree.links.new(p['Roughness'].links[0].from_socket,moisture.inputs[2])
                tree.links.new(moisture.outputs[0],p['Roughness'])
                damp = node(tree,'MixRGB',120,1480)
                damp.inputs[2].default_value = (.022,.027,.028,1)
                tree.links.new(coat.outputs[0],damp.inputs[1])
                # Keep some green pigment visible even in saturated crevices.
                damp_factor = node(tree,'Math',-140,1280)
                damp_factor.operation = 'MULTIPLY'
                damp_factor.inputs[1].default_value = .79
                tree.links.new(runoff.outputs[0],damp_factor.inputs[0])
                tree.links.new(damp_factor.outputs[0],damp.inputs[0])
                tree.links.new(damp.outputs[0],p['Base Color'])
                salts = node(tree,'MapRange',-160,1810)
                salts.inputs['From Min'].default_value = .43
                salts.inputs['From Max'].default_value = .74
                salts.inputs['To Max'].default_value = .46
                deposit = node(tree,'Math',-410,1810)
                deposit.operation = 'MULTIPLY'
                tree.links.new(stain.outputs[0],deposit.inputs[0])
                tree.links.new(runoff.outputs[0],deposit.inputs[1])
                tree.links.new(deposit.outputs[0],salts.inputs[0])
                calcite = node(tree,'MixRGB',350,1710)
                calcite.inputs[2].default_value = (.218,.154,.093,1)
                tree.links.new(salts.outputs[0],calcite.inputs[0])
                tree.links.new(damp.outputs[0],calcite.inputs[1])
                tree.links.new(calcite.outputs[0],p['Base Color'])
                if name=='Basalt intertidal':
                    # A separate runoff mask keeps the elevated spill ledges slick.
                    film = node(tree,'Math',-390,1360)
                    film.operation = 'MULTIPLY_ADD'
                    film.inputs[1].default_value = -.38
                    tree.links.new(mask.outputs[0],film.inputs[0])
                    tree.links.new(dry.outputs[0],film.inputs[2])
                    film.use_clamp = True
                    tree.links.new(film.outputs[0],moisture.inputs[2])
                    mineral = node(tree,'MixRGB',340,1440)
                    mineral.inputs[1].default_value = (.014,.023,.021,1)
                    tree.links.new(film.outputs[0],mineral.inputs[0])
                    tree.links.new(calcite.outputs[0],mineral.inputs[2])
                    tree.links.new(mineral.outputs[0],p['Base Color'])
                for scale,depth in ((23,.017),(340,.0014)):
                    grit = node(tree,'TexNoise',-1030,-650-scale)
                    grit.inputs['Scale'].default_value = scale
                    grit.inputs['Detail'].default_value = 2
                    tree.links.new(coords.outputs['Object'],grit.inputs[0])
                    grain_bump = node(tree,'Bump',-520,-650-scale)
                    grain_bump.inputs['Distance'].default_value = depth
                    tree.links.new(grit.outputs[0],grain_bump.inputs['Height'])
                    tree.links.new(p['Normal'].links[0].from_socket,grain_bump.inputs['Normal'])
                    tree.links.new(grain_bump.outputs[0],p['Normal'])
    if name=='Glacial lace':
        # Entrained air increases with flight time below the lip.
        air = node(tree,'Math',-640,-520)
        air.operation = 'MULTIPLY_ADD'
        air.inputs[1].default_value = .036
        tree.links.new(root.outputs[0],air.inputs[0])
        tree.links.new(relief,air.inputs[2])
        white = node(tree,'MapRange',-410,-520)
        white.inputs['From Min'].default_value = .49
        white.inputs['From Max'].default_value = .76
        tree.links.new(air.outputs[0],white.inputs[0])
        mix.inputs[7].default_value = (.69,.83,.79,1)
        tree.links.new(white.outputs[0],mix.inputs[0])

        transmission = node(tree,'MapRange',-180,-520)
        transmission.inputs['To Min'].default_value = .82
        transmission.inputs['To Max'].default_value = .28
        tree.links.new(white.outputs[0],transmission.inputs[0])
        tree.links.new(transmission.outputs[0],p['Transmission Weight'])
        opacity = node(tree,'MapRange',-390,-310)
        opacity.inputs['To Min'].default_value = .58
        opacity.inputs['To Max'].default_value = .93
        tree.links.new(white.outputs[0],opacity.inputs[0])
        tree.links.new(opacity.outputs[0],p['Alpha'])
    if leaf:
        trans = node(tree, 'BsdfTranslucent', 140, -280)
        trans.inputs[0].default_value = (*color, 1)
        mix = node(tree, 'MixShader', 380, 200)
        mix.inputs[0].default_value = .42
        if name=='Backlit linen':
            tree.links.new(coat.outputs[0],trans.inputs[0])
            mix.inputs[0].default_value = .69
        if name=='Faded sailcloth':
            tree.links.new(p['Base Color'].links[0].from_socket,trans.inputs[0])
            mix.inputs[0].default_value = .46
            p['Sheen Weight'].default_value = .24
        if name.startswith('Oak leaf'):
            p['Roughness'].default_value = (.51,.41,.32,.27)[int(name[-1])]
            facing = node(tree,'LayerWeight',-210,-480)
            scatter = node(tree,'Math',120,-480)
            scatter.operation = 'MULTIPLY_ADD'
            scatter.inputs[1].default_value = .24
            scatter.use_clamp = True
            scatter.inputs[2].default_value = (.62,.74,.84,.89)[int(name[-1])]
            tree.links.new(facing.outputs['Facing'],scatter.inputs[0])
            thickness = node(tree,'Attribute',-440,-760)
            thickness.attribute_name = 'blade_thickness'
            transmit = node(tree,'Math',300,-650)
            transmit.operation = 'MULTIPLY_ADD'
            transmit.inputs[1].default_value = -.36
            transmit.use_clamp = True
            tree.links.new(thickness.outputs['Fac'],transmit.inputs[0])
            tree.links.new(scatter.outputs[0],transmit.inputs[2])
            tree.links.new(transmit.outputs[0],mix.inputs[0])
        tree.links.new(shader.outputs[0], mix.inputs[1])
        tree.links.new(trans.outputs[0], mix.inputs[2])
        out = tree.nodes.get('Material Output')
        out.location.x = 610
        tree.links.new(mix.outputs[0], out.inputs[0])
    return m


def airlight():
    # One continuous medium. Extinction reaches zero inside every boundary.
    air = bpy.data.materials.new('Marine inversion')
    tree = air.node_tree
    tree.nodes.remove(tree.nodes['Principled BSDF'])
    position = node(tree,'NewGeometry',-1380,0).outputs['Position']
    height = node(tree,'SeparateXYZ',-1160,200)
    tree.links.new(position,height.inputs[0])
    horizontal = node(tree,'VectorMath',-1160,-120)
    horizontal.operation = 'MULTIPLY'
    horizontal.inputs[1].default_value = (1,1,0)
    tree.links.new(position,horizontal.inputs[0])
    radius = node(tree,'VectorMath',-950,-120)
    radius.operation = 'LENGTH'
    tree.links.new(horizontal.outputs[0],radius.inputs[0])
    def fade(source,lo,hi,start,end,y):
        f = node(tree,'MapRange',-720,y)
        f.interpolation_type = 'SMOOTHSTEP'
        tree.links.new(source,f.inputs[0])
        for i,value in enumerate((lo,hi,start,end),1):
            f.inputs[i].default_value = value
        return f.outputs[0]
    density = fade(height.outputs['Z'],-9,76,.000032,0,520)
    for i,factor in enumerate((
            fade(radius.outputs['Value'],126,386,1,87,210),
            fade(radius.outputs['Value'],410,643,1,0,-100),
            fade(height.outputs['Z'],-22,-15,0,1,-410))):
        product = node(tree,'Math',-490+i*172,250-i*140)
        product.operation = 'MULTIPLY'
        tree.links.new(density,product.inputs[0])
        tree.links.new(factor,product.inputs[1])
        density = product.outputs[0]
    scatter = node(tree,'VolumeScatter',50,0)
    # Cycles 5.3.1 crashes when optimizing MixRGB in a volume shader.
    haze = node(tree,'ValToRGB',-220,-310)
    haze.color_ramp.interpolation = 'LINEAR'
    haze.color_ramp.elements[0].color = (.87,.92,.98,1)
    haze.color_ramp.elements[1].color = (.39,.65,1,1)
    tree.links.new(fade(radius.outputs['Value'],129,355,0,1,-670),haze.inputs[0])
    tree.links.new(haze.outputs[0],scatter.inputs['Color'])
    scatter.inputs['Anisotropy'].default_value = .16
    tree.links.new(density,scatter.inputs['Density'])
    tree.links.new(scatter.outputs[0],tree.nodes['Material Output'].inputs['Volume'])
    loft([[radial(i*tau/48)*660+Z*z for i in range(48)] for z in (-24,98)],air)
    flush('Marine inversion')

    # Broad open-sky return from the camera side of the backlit island.
    sky = bpy.data.lights.new('Southern sky bounce','AREA')
    sky.shape = 'DISK'
    sky.size = 32
    sky.energy = 15300
    sky.color = (.69,.85,1)
    sky.specular_factor = 0
    sky.volume_factor = 0
    fill = place('Southern sky bounce',sky,(-15,-31,18))
    fill.rotation_euler = (V((0,0,4))-fill.location).to_track_quat('-Z','Y').to_euler()

    bounce = sky.copy()
    bounce.size = 25
    bounce.energy = 5470
    bounce.color = (.72,.86,1)
    up = place('Sea return',bounce,(1,-10,SEA+1.3))
    # The tilted return disk intersects the sea. Keep only its diffuse fill.
    up.visible_camera = up.visible_glossy = up.visible_transmission = False
    up.rotation_euler = (V((-3,0,-6))-up.location).to_track_quat('-Z','Y').to_euler()


def palette():
    global soil, moss, oak, wood, endgrain, trim, red, tile, gold, gilt, plaster, glass, rock, grass, leaves
    global clay_edge, clays, panes, violet, cream, teal, falls, light, iron, paving, flowers
    oak = material('Furrowed oak',(.137,.081,.043),.86,(3.18,.57))
    wood = material('Chestnut',(.211,.102,.048),.72,(5,.026))
    endgrain = material('Cut timber',(.195,.088,.036),.81,(4,.005))
    trim = material('Smoke darkened beams',(.068,.041,.026),.78,(5,.034))
    red = material('Oxide red cedar',(.219,.069,.038),.75,(4,.023))
    tile = material('Fired clay',(.29,.105,.059),.74,(12,.009))
    clay_edge = material('Scuffed terracotta',(.213,.092,.051),.86)
    gold = material('Oxidized bronze',(.274,.151,.065),.45,(5,.008))
    gilt = gold
    plaster = material('Honey limewash',(.468,.389,.297),.88,(4.7,.024))
    glass = material('Wavy window glass',(.94,.97,.98),.043,(2.2,.005))
    glazing = glass.node_tree.nodes['Principled BSDF'].inputs
    glazing['Transmission Weight'].default_value = 1
    glazing['IOR'].default_value = 1.52
    glazing['Coat Weight'].default_value = .43
    pane_finish = node(glass.node_tree,'NewGeometry',-720,580)
    haze = node(glass.node_tree,'MapRange',-380,570)
    haze.inputs['To Min'].default_value = .024
    haze.inputs['To Max'].default_value = .076
    glass.node_tree.links.new(pane_finish.outputs['Random Per Island'],haze.inputs[0])
    glass.node_tree.links.new(haze.outputs[0],glazing['Roughness'])
    panes = [trim]
    for temperature,power in ((2200,.052),(2670,2.46),(2480,.27)):
        lining = material('Interior %d K'%temperature,(.11,.057,.03),glow=power)
        t = lining.node_tree
        heat = node(t,'Blackbody',-450,0)
        heat.inputs[0].default_value = temperature
        t.links.new(heat.outputs[0],t.nodes['Principled BSDF'].inputs['Emission Color'])
        panes.append(lining)
    violet = [material('Wisteria',c,leaf=True) for c in ((.39,.12,.67),(.83,.48,.98))]
    clays = [tile,material('Sienna',(.148,.061,.036),rough=.73,texture=(11,.008)),material('Sun baked clay',(.36,.14,.087),rough=.73,texture=(14,.007))]
    light = material('Fire silk', (1,.45,.08), glow=1.8)
    rock = [material('Basalt %d'%i, c, rough=(.68,.81,.61,.77)[i], texture=(1.42,.094)) for i,c in enumerate(
        [(.116,.124,.127),(.197,.184,.159),(.043,.058,.071),(.184,.129,.081)])]
    paving = material('Sandstone', (.57,.42,.28), texture=(5,.04))
    soil = material('Damp loam',(.092,.052,.028),.92,(7,.065))
    moss = material('Wet seam moss',(.056,.079,.031),.83,(5,.036))
    grass = material('Velvet meadow', (.107,.152,.048), texture=(3,.07))
    leaves = [material('Oak leaf %d'%i, c, leaf=True) for i,c in enumerate(
        [(.041,.068,.018),(.085,.134,.033),(.169,.235,.052),(.381,.463,.103)])]
    cream = material('Canvas', (.99,.84,.52))
    teal = material('Weathered copper tiles', (.101,.12,.109), .76,(9,.022))
    falls = material('Glacial lace', (.21,.46,.41), .072, (4.7,.011))
    water = falls.node_tree.nodes['Principled BSDF'].inputs
    water['IOR'].default_value = 1.333
    iron = material('Deep slate', (.058,.065,.069),.68,(18,.016))
    flowers = [cream, gold, red, material('Wild rose', (.98,.14,.28))]


def group(name):
    global collection
    collection = bpy.data.collections.new(name)
    scene.collection.children.link(collection)


def place(name, data, pos=(0,0,0)):
    obj = bpy.data.objects.new(name, data)
    collection.objects.link(obj)
    obj.location = pos
    return obj


# Batch by architectural assembly to avoid thousands of separate Blender objects.
verts, faces, slots, indices, smooth = [], [], {}, [], []


def face(ids, mat, soft=False):
    faces.append(ids)
    indices.append(slots.setdefault(mat, len(slots)))
    smooth.append(soft)


grain_coords = {}


def flush(name):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    for m in slots:
        mesh.materials.append(m)
    mesh.polygons.foreach_set('material_index', indices)
    mesh.polygons.foreach_set('use_smooth', smooth)
    if grain_coords:
        attr = mesh.attributes.new('grain','FLOAT_VECTOR','POINT')
        for i,co in grain_coords.items():
            attr.data[i].vector = co
        grain_coords.clear()
    mesh.update()
    for items in (verts, faces, slots, indices, smooth):
        items.clear()
    return place(name, mesh)


X, Y, Z = V((1,0,0)), V((0,1,0)), V((0,0,1))


def radial(a):
    return X*cos(a) + Y*sin(a)


def loft(rows, mat, soft=False, caps=True):
    n = len(rows[0])
    base = len(verts)
    for row in rows:
        verts.extend(row)
    for j in range(len(rows)-1):
        for i in range(n):
            a = base+j*n+i
            b = base+j*n+(i+1)%n
            face((a,b,b+n,a+n), mat(j,i) if callable(mat) else mat, soft)
    if caps:
        face(tuple(reversed(range(base,base+n))), mat(0,0) if callable(mat) else mat)
        face(tuple(range(len(verts)-n,len(verts))), mat(len(rows)-2,0) if callable(mat) else mat)


def box(p, size, mat, u=X, v=Y, w=Z):
    a,b,c = [axis*s*.5 for s,axis in zip(size,(u,v,w))]
    slate = mat==iron and size[2]<.16 and min(size[:2])>.18
    quay = V(p).z<SEA+1.2 and (mat in rock or mat.name=='Basalt quay')
    if mat in (wood,trim,red,paving,teal) or slate or mat in clays or quay:
        axes = [a,b,c]
        k = max(range(3),key=lambda i:size[i])
        length,y,z = axes[k:]+axes[:k]
        bevel = min(.089,y.length*.54,z.length*.54)
        by,bz = 1-bevel/y.length,1-bevel/z.length
        rows = []
        profile = [(-by,-1),(by,-1),(1,-bz),(1,bz),(by,1),(-by,1),(-1,bz),(-1,-bz)]
        if mat in (wood,trim,red):
            ry,rz = .707+.293*by,.707+.293*bz
            profile = [(-by,-1),(by,-1),(ry,-rz),(1,-bz),(1,bz),(ry,rz),
                       (by,1),(-by,1),(-ry,rz),(-1,bz),(-1,-bz),(-ry,-rz)]
        warp = mat in (wood,trim,red) and length.length>.82
        # A V-shaped check opens at the exposed end and closes toward midspan.
        checked = warp and mat==red and sin(V(p).x*7+V(p).y*5)>.08
        if checked:
            profile[7:7] = [(.13,1),(.06,1),(-.01,1)]
        for sign in ((-1,0,1) if warp else (-1,1)):
            row = []
            for j,l in profile:
                if mat in (wood,trim,red):
                    grain_coords[len(verts)+len(rows)*len(profile)+len(row)] = (sign*length.length,j*y.length,l*z.length)
                chip = min(.19,.032/length.length)*max(0,sin(17*V(p).y+len(row)*1.21+sign*2))**9
                if mat in (paving,teal) or slate or mat in clays or quay:
                    chip = (.14 if quay else .41 if mat==paving else .38 if slate else .29)*max(0,sin(13*V(p).x+7*V(p).z+len(row)*2.4+sign))**4
                point = V(p)+sign*length*(1-chip)+j*y*(1-chip)+l*z*(1-chip)
                if checked and sign==1 and len(row)==8:
                    point -= z*.68+length.normalized()*.094
                if sign==0:
                    point += y.normalized()*min(.061,.028*length.length)*sin(V(p).x*7+V(p).z+V(p).y*3)
                    point -= Z*min(.064,.018*length.length**2)*(.66+.55*cos(V(p).y*9+V(p).x))
                row.append(point)
            rows.append(row)
        if (mat in clays or mat==teal or slate) and sin(23*V(p).x+11*V(p).y+7*V(p).z)>.54:
            # Cut a whole corner off both faces of the thin tile.
            sign = 1 if sin(V(p).z*9)>0 else -1
            for j in (1,2,3,4):
                rows[int(sign>0)][j] -= sign*length*(.51 if j in (2,3) else .26)
        loft(rows,lambda j,i: clay_edge if mat in clays and i%2 and sin(V(p).x*17+i+V(p).y*9)>.12 else mat)
        if mat in (wood,trim,red):
            indices[-2:] = [slots.setdefault(endgrain,len(slots))]*2
        return
    loft([[V(p)+h-a-b,V(p)+h+a-b,V(p)+h+a+b,V(p)+h-a+b] for h in (-c,c)], mat)


def tube(points, widths, mat, n=8, grain=0):
    pts = list(map(V,points))
    rows = []
    u = None
    distance = 0
    for j,p in enumerate(pts):
        d = (pts[min(j+1,len(pts)-1)]-pts[max(j-1,0)]).normalized()
        if u is None:
            u = d.orthogonal()
        v = d.cross(u).normalized()
        u = v.cross(d)
        r = widths[j] if isinstance(widths,list) else widths
        rows.append([p+(u*cos(i*tau/n)+v*sin(i*tau/n))*r*
                     (1+grain*(sin(i*2.4+j*.49)-(.93*max(0,cos(i*1.83+j*.095))**6 if mat==oak else 0))) for i in range(n)])
        if mat in (wood,trim,red):
            if j:
                distance += (p-pts[j-1]).length
            for i in range(n):
                grain_coords[len(verts)+j*n+i] = (distance,r*cos(i*tau/n),r*sin(i*tau/n))
    loft(rows, mat, True)
    if mat in (wood,trim,red):
        indices[-2:] = [slots.setdefault(endgrain,len(slots))]*2


def rod(a,b,r,m,n=8):
    tube([a,b], r, m, n)


def oval(p, scale, mat, n=9, jitter=0):
    a,b,c = scale
    rows = []
    for t in (-1.49,-.86,-.31,.31,.86,1.49):
        rows.append([V(p)+V((a*cos(i*tau/n)*cos(t),b*sin(i*tau/n)*cos(t),c*sin(t)))*
                     (1+rand(-jitter,jitter)) for i in range(n)])
    loft(rows, mat, not jitter or mat in rock or mat==grass)


def loop(p,r,width,mat,u=X,v=Y):
    tube([V(p)+r*(cos(i*tau/40)*u+sin(i*tau/40)*v) for i in range(41)],width,mat)


def spectrum():
    # Log-spaced deep-water bands. Short chop spreads further across the wind.
    wind = Random(413)
    for band,(wavelength,amplitude) in enumerate(((71,.084),(34,.052),(16,.027),(7.9,.016),(3.7,.01),
                                              (1.86,.009),(1.21,.006),(.94,.0036),(.76,.0024))):
        for j in range(9):
            k = tau/wavelength*wind.uniform(.82,1.19)
            crossing = j >= (5 if band<4 else 4)
            angle = (-.67+.064*band if crossing else 1.19+.28*sin(2.4*band))+wind.gauss(0,.29+.033*band)
            u,v = k*cos(angle),k*sin(angle)
            phase,a = wind.random()*tau,amplitude*wind.uniform(.65,1.2)
            if crossing:
                a *= .31 if band<3 else .78
            yield u,v,phase,a,sqrt(9.81*k)
            # Bound harmonics steepen the forward face and flatten the trough.
            if band<3:
                yield 2*u,2*v,2*phase-pi/2,.15*a,2*sqrt(9.81*k)


waves = tuple(spectrum())


# Resolve the plunge pools and inner reefs, then widen toward the horizon.
half = [i*.16 for i in range(181)]
# Ease spacing from 16 to 20 cm across the outer reefs.
half.extend(28.8+.16*i+.0005*i*i for i in range(1,41))
half.extend(36+i*.2 for i in range(1,121))
while half[-1]<800:
    half.append(min(800,half[-1]+.2+.022*(half[-1]-60)))
axis = [-x for x in half[:0:-1]]+half


def wave_fields():
    # Fade each band between eight and four samples per wavelength, including drivers.
    x = np.asarray(axis)
    spacing = np.gradient(x)
    fields = np.zeros((2,2,len(x),len(x)),dtype=np.float32)
    # Broad gusts modulate short waves without disturbing the underlying swell.
    gust = .46*np.sin(.19*x-.079*x[:,None]+1.6*np.cos(.13*x+.09*x[:,None]))
    gust += .38*np.cos(.31*x+.12*x[:,None]+np.sin(.26*x[:,None]))
    fetch = np.clip(.79+.78*gust+.31*np.sin(.51*x-.21*x[:,None]+3*gust),.39,1.4)
    # Wind travels along (.37,.93). The lee widens as the flow recovers.
    for cx,cy,r in ((0,0,14),(-27,-4,4.6)):
        along = .37*(x-cx)+.93*(x[:,None]-cy)
        across = .93*(x-cx)-.37*(x[:,None]-cy)
        lee = np.maximum(0,along)
        fetch *= 1-.52*np.exp(-(across/(r+.18*lee))**2-lee/(3*r)-(np.minimum(0,along)/r)**2)
    # Reflected chop spreads upstream from the two plunge pools.
    for cx,cy in ((-7,21),(7,19)):
        radius = np.hypot(x-cx,x[:,None]-cy)
        fetch += (.63+.24*np.sin(1.53*radius+gust))*np.exp(-radius/11)
    # Bend short crests with a smooth displacement, keeping phase continuous.
    veer = 1.32*gust+.73*np.sin(.087*x+.15*x[:,None])
    # Accumulate slope variance on the 1D spacing table before expanding to XY.
    lost = np.zeros_like(spacing)
    for u,v,phase,a,omega in waves:
        k = sqrt(u*u+v*v)
        resolved = np.clip(2-8*spacing*k/tau,0,1)
        resolved *= resolved*(3-2*resolved)
        lost += .5*(a*k)**2*(1-resolved**2)
        weight = a*np.minimum(resolved[:,None],resolved)
        if omega>2.8:
            weight *= fetch*(1.01+.12*((.37*u+.93*v)**2/(u*u+v*v)))
        angle = x*u+x[:,None]*v+phase+.67*gust*(u-v)
        if omega>2.8:
            angle += (.93*u-.37*v)*veer*.52+.23*k*gust
        if 2.8<omega<5:
            # Concentrate short breaking crests in exposed gusts.
            angle += .29*np.maximum(fetch-.55,0)*np.cos(angle)
        band = fields[int(omega>2.8)]
        band[0] += weight*np.sin(angle)
        band[1] += weight*np.cos(angle)
    missing = np.sqrt(np.maximum(lost[:,None],lost)-lost.min())
    return fields,missing,fetch


def animate_swell(sea,fields):
    basis = sea.shape_key_add(name='Basis')
    coords = np.empty(len(basis.data)*3,dtype=np.float32)
    basis.data.foreach_get('co',coords)
    for band,frequency in enumerate((1.32,4.16)):
        for component,driver in enumerate(('cos','-sin')):
            key = sea.shape_key_add(name='Rolling swell')
            displaced = coords.copy()
            displaced[2:3*len(axis)**2:3] += fields[band,component].ravel()
            key.data.foreach_set('co',displaced)
            key.slider_min = -2
            offset = '-1' if component==0 else ''
            key.driver_add('value').driver.expression = f'{driver}((frame-1)*{frequency}/24){offset}'


def bank(name, density, color):
    # Generated coordinates normalize each volume to a unit box.
    m = bpy.data.materials.new(name)
    t = m.node_tree
    t.nodes.remove(t.nodes['Principled BSDF'])
    coord = node(t,'TexCoord',-1140,0)
    radius = node(t,'VectorMath',-910,180)
    radius.operation = 'DISTANCE'
    radius.inputs[1].default_value = (.5,.5,.5)
    t.links.new(coord.outputs['Generated'],radius.inputs[0])
    fade = node(t,'MapRange',-680,180)
    fade.interpolation_type = 'SMOOTHSTEP'
    fade.inputs['From Min'].default_value = .27 if name=='Apricot cumulus' else .19
    fade.inputs['From Max'].default_value = .46
    fade.inputs['To Min'].default_value = density
    fade.inputs['To Max'].default_value = 0
    t.links.new(radius.outputs['Value'],fade.inputs[0])
    noise = node(t,'TexNoise',-910,-130)
    noise.inputs['Scale'].default_value = 5
    noise.inputs['Detail'].default_value = 5 if name=='Apricot cumulus' else 3
    source = coord.outputs['Generated']
    if name=='Apricot cumulus':
        noise.inputs['Distortion'].default_value = .68
        source = coord.outputs['Object']
        noise.inputs['Scale'].default_value = .026
        noise.inputs['Roughness'].default_value = .63
    if name=='Plunge spray':
        shear = node(t,'VectorMath',-1360,-240)
        shear.operation = 'MULTIPLY_ADD'
        shear.inputs[1].default_value = (-.24,-.39,0)
        height = node(t,'SeparateXYZ',-1580,-240)
        t.links.new(source,height.inputs[0])
        t.links.new(height.outputs['Z'],shear.inputs[0])
        t.links.new(source,shear.inputs[2])
        source = shear.outputs[0]
        # Shift the density core downwind with height, inside a single volume.
        fade.inputs['From Max'].default_value = .43
        radius.inputs[1].default_value = (.38,.305,.5)
        t.links.new(source,radius.inputs[0])
        noise.inputs['Distortion'].default_value = .78
        noise.inputs['Scale'].default_value = 4.3
        flow = node(t,'VectorMath',-1120,-280)
        flow.operation = 'ADD'
        flow.inputs[1].driver_add('default_value',0).driver.expression = '-frame*.009'
        flow.inputs[1].driver_add('default_value',1).driver.expression = '-frame*.017'
        flow.inputs[1].driver_add('default_value',2).driver.expression = '-frame*.007'
        t.links.new(source,flow.inputs[0])
        source = flow.outputs[0]
    t.links.new(source,noise.inputs[0])
    mask = node(t,'MapRange',-680,-130)
    mask.inputs['From Min'].default_value = .483 if name=='Apricot cumulus' else .454
    mask.inputs['From Max'].default_value = .514 if name=='Apricot cumulus' else .605
    if name=='Apricot cumulus':
        # Scud cuts channels through the fringe without hollowing out dense towers.
        billow = node(t,'TexNoise',-920,-720)
        billow.inputs['Scale'].default_value = .113
        billow.inputs['Detail'].default_value = 2
        t.links.new(source,billow.inputs[0])
        erosion = node(t,'Math',-680,-720)
        erosion.operation = 'MULTIPLY_ADD'
        erosion.inputs[1].default_value = -.78
        erosion.inputs[2].default_value = .39
        t.links.new(billow.outputs[0],erosion.inputs[0])
        density_noise = node(t,'Math',-440,-720)
        density_noise.operation = 'ADD'
        t.links.new(noise.outputs[0],density_noise.inputs[0])
        t.links.new(erosion.outputs[0],density_noise.inputs[1])
        t.links.new(density_noise.outputs[0],mask.inputs[0])
    else:
        t.links.new(noise.outputs[0],mask.inputs[0])
    blend = node(t,'Math',-450,100)
    blend.operation = 'MULTIPLY'
    t.links.new(fade.outputs[0],blend.inputs[0])
    t.links.new(mask.outputs[0],blend.inputs[1])
    vol = node(t,'VolumeScatter',-220,100)
    vol.inputs['Color'].default_value = (*color,1)
    if name=='Plunge spray':
        vol.inputs['Anisotropy'].default_value = .33
    t.links.new(blend.outputs[0],vol.inputs['Density'])
    t.links.new(vol.outputs[0],t.nodes['Material Output'].inputs['Volume'])
    if name=='Apricot cumulus':
        vol.inputs['Anisotropy'].default_value = .54
        altitude = node(t,'SeparateXYZ',-910,-460)
        t.links.new(coord.outputs['Generated'],altitude.inputs[0])
        base = node(t,'MapRange',-680,-460)
        base.inputs['From Min'].default_value = .19
        base.inputs['From Max'].default_value = .27
        t.links.new(altitude.outputs['Z'],base.inputs[0])
        tint = node(t,'ValToRGB',-440,-590)
        tint.color_ramp.elements[0].position = .28
        tint.color_ramp.elements[0].color = (.34,.44,.56,1)
        tint.color_ramp.elements[1].position = .66
        tint.color_ramp.elements[1].color = (*color,1)
        t.links.new(altitude.outputs['Z'],tint.inputs[0])
        t.links.new(tint.outputs[0],vol.inputs['Color'])
        cutoff = node(t,'Math',-450,-260)
        cutoff.operation = 'MULTIPLY'
        t.links.new(base.outputs[0],cutoff.inputs[0])
        t.links.new(blend.outputs[0],cutoff.inputs[1])
        t.links.new(cutoff.outputs[0],vol.inputs['Density'])
    return m


reefs = ((-44,11,.62,31),(36,27,-.88,14),(44,-24,-1.12,33),(-64,-37,.51,11))


def ocean():
    group('01 • Sea and atmosphere')
    water = material('Jade strait', (.011,.122,.156), .075, (1.2,.003))
    tree = water.node_tree
    p = tree.nodes['Principled BSDF'].inputs
    p['IOR'].default_value = 1.333
    p['Transmission Weight'].default_value = .94
    absorption = node(tree,'VolumeAbsorption',250,-600)
    absorption.inputs['Color'].default_value = (.042,.354,.527,1)
    # The volume samples world depth along the ray, independent of surface attributes.
    level = node(tree,'SeparateXYZ',-630,-1100)
    tree.links.new(node(tree,'NewGeometry',-860,-1100).outputs['Position'],level.inputs[0])
    extinction = node(tree,'MapRange',-370,-1100)
    extinction.inputs['From Min'].default_value = SEA-10
    extinction.inputs['From Max'].default_value = SEA
    extinction.inputs['To Min'].default_value = .54
    extinction.inputs['To Max'].default_value = .128
    tree.links.new(level.outputs['Z'],extinction.inputs[0])
    tree.links.new(extinction.outputs[0],absorption.inputs['Density'])
    # A small in-scattered component softens the long shadows beneath the reefs.
    scatter = node(tree,'VolumeScatter',250,-780)
    scatter.inputs['Color'].default_value = (.29,.61,.78,1)
    silt = node(tree,'MapRange',-100,-920)
    silt.inputs['From Min'].default_value = SEA-9
    silt.inputs['From Max'].default_value = SEA
    silt.inputs['To Min'].default_value = .027
    silt.inputs['To Max'].default_value = .056
    tree.links.new(level.outputs['Z'],silt.inputs[0])
    tree.links.new(silt.outputs[0],scatter.inputs['Density'])
    scatter.inputs['Anisotropy'].default_value = .18
    volume = node(tree,'AddShader',490,-610)
    tree.links.new(absorption.outputs[0],volume.inputs[0])
    tree.links.new(scatter.outputs[0],volume.inputs[1])
    tree.links.new(volume.outputs[0],tree.nodes['Material Output'].inputs['Volume'])
    fine = node(tree,'TexNoise',-970,-350)
    fine.noise_dimensions = '4D'
    fine.inputs['W'].driver_add('default_value').driver.expression = 'frame * 0.017'
    fine.inputs['Scale'].default_value = 17
    rough = node(tree,'MapRange',-395,520)
    rough.inputs['From Min'].default_value = .28
    rough.inputs['From Max'].default_value = .71
    rough.inputs['To Min'].default_value = .068
    rough.inputs['To Max'].default_value = .139
    gust = node(tree,'TexNoise',-710,620)
    gust.inputs['Scale'].default_value = .19
    gust.inputs['Detail'].default_value = 3
    tree.links.new(tree.nodes['Surface flow'].outputs[0],gust.inputs[0])
    exposure = node(tree,'Attribute',-930,1050)
    exposure.attribute_name = 'wind_exposure'
    local = node(tree,'Math',-690,1050)
    local.operation = 'MULTIPLY_ADD'
    local.inputs[2].default_value = .09
    tree.links.new(gust.outputs[0],local.inputs[0])
    tree.links.new(exposure.outputs['Fac'],local.inputs[1])
    tree.links.new(local.outputs[0],rough.inputs[0])
    # Only isolated capillary facets retain a sharp solar reflection.
    glint = node(tree,'MapRange',-580,335)
    glint.inputs['From Min'].default_value = .61
    glint.inputs['From Max'].default_value = .735
    glint.inputs['To Min'].default_value = 1
    glint.inputs['To Max'].default_value = .52
    crest = node(tree,'Math',-800,335)
    crest.operation = 'MULTIPLY_ADD'
    crest.inputs[1].default_value = .46
    tree.links.new(level.outputs['Z'],crest.inputs[0])
    # Offset absolute height so only high, smooth facets flash.
    crest.inputs[2].default_value = -.46*SEA
    sparkle = node(tree,'Math',-800,155)
    sparkle.operation = 'ADD'
    tree.links.new(crest.outputs[0],sparkle.inputs[0])
    tree.links.new(fine.outputs[0],sparkle.inputs[1])
    tree.links.new(sparkle.outputs[0],glint.inputs[0])
    finish = node(tree,'Math',-160,520)
    finish.operation = 'MULTIPLY'
    tree.links.new(rough.outputs[0],finish.inputs[0])
    tree.links.new(glint.outputs[0],finish.inputs[1])
    fine.inputs['Detail'].default_value = 2
    cross = node(tree,'TexNoise',-970,-590)
    cross.inputs['Scale'].default_value = 4.6
    cross.inputs['Detail'].default_value = 2
    tint = next(n for n in tree.nodes if n.type=='MIX')
    current = tree.nodes['Surface flow'].outputs[0]
    for tex,angle,scale in ((fine,1.19,(.76,1.76,.35)),(cross,-.64,(.78,1.57,.35))):
        wind = node(tree,'VectorRotate',-1450,tex.location.y)
        wind.rotation_type = 'Z_AXIS'
        wind.inputs['Angle'].default_value = pi/2-angle
        tree.links.new(current,wind.inputs['Vector'])
        stretch = node(tree,'VectorMath',-1210,tex.location.y)
        stretch.operation = 'MULTIPLY'
        stretch.inputs[1].default_value = scale
        tree.links.new(wind.outputs['Vector'],stretch.inputs[0])
        tree.links.new(stretch.outputs[0],tex.inputs[0])
    chop = node(tree,'Math',-710,-420)
    chop.operation = 'MULTIPLY_ADD'
    chop.inputs[1].default_value = .81
    tree.links.new(fine.outputs[0],chop.inputs[0])
    tree.links.new(cross.outputs[0],chop.inputs[2])
    bump = node(tree,'Bump',-380,-350)
    ripple = node(tree,'MapRange',-465,760)
    ripple.inputs['From Min'].default_value = .37
    ripple.inputs['From Max'].default_value = .65
    ripple.inputs['To Min'].default_value = .61
    tree.links.new(local.outputs[0],ripple.inputs[0])
    tree.links.new(ripple.outputs[0],bump.inputs['Strength'])
    tree.links.new(chop.outputs[0],bump.inputs['Height'])
    tree.links.new(p['Normal'].links[0].from_socket,bump.inputs['Normal'])
    tree.links.new(bump.outputs[0],p['Normal'])
    tint.inputs[6].default_value = (.033,.148,.146,1)
    tint.inputs[7].default_value = (.012,.064,.091,1)
    fields,missing,fetch = wave_fields()
    slope = node(tree,'Attribute',-720,-840)
    slope.attribute_name = 'unresolved_slope'
    broadening = node(tree,'Math',60,520)
    broadening.operation = 'MULTIPLY_ADD'
    broadening.inputs[1].default_value = .24
    tree.links.new(slope.outputs['Fac'],broadening.inputs[0])
    tree.links.new(finish.outputs[0],broadening.inputs[2])
    tree.links.new(broadening.outputs[0],p['Roughness'])
    amplitude = node(tree,'Math',-490,-840)
    amplitude.operation = 'MULTIPLY_ADD'
    amplitude.inputs[1].default_value = .053
    amplitude.inputs[2].default_value = .0043
    tree.links.new(slope.outputs['Fac'],amplitude.inputs[0])
    tree.links.new(amplitude.outputs[0],bump.inputs['Distance'])
    surface = SEA+fields[:,0].sum(axis=0)
    n = len(axis)
    for j,y in enumerate(axis):
        for i,x in enumerate(axis):
            k = len(verts)
            verts.append((x,y,float(surface[j,i])))
            if i and j:
                face((k-n-1,k-n,k,k-1),water,True)
    soundings = node(tree,'Attribute',-960,780)
    soundings.attribute_name = 'water_depth'
    depth = node(tree,'MapRange',-710,780)
    depth.inputs['From Min'].default_value = 2
    depth.inputs['From Max'].default_value = 11
    tree.links.new(soundings.outputs['Fac'],depth.inputs[0])
    tree.links.new(depth.outputs[0],tint.inputs[0])
    clarity = node(tree,'MapRange',-415,930)
    clarity.inputs['To Min'].default_value = .82
    clarity.inputs['To Max'].default_value = .93
    tree.links.new(depth.outputs[0],clarity.inputs[0])
    tree.links.new(clarity.outputs[0],p['Transmission Weight'])
    # Close the refracting boundary so the optical path ends at the seabed.
    rim = [*range(n-1),*range(n-1,n*n-1,n),*range(n*n-1,n*n-n,-1),*range(n*n-n,0,-n)]
    bottom = len(verts)
    verts.extend((verts[i][0],verts[i][1],SEA-22) for i in rim)
    for j,a in enumerate(rim):
        k = (j+1)%len(rim)
        face((a,bottom+j,bottom+k,rim[k]),water)
    face(tuple(reversed(range(bottom,len(verts)))),water)
    sea = flush('Ripples • 1600 m')
    slopes = np.zeros(len(sea.data.vertices),dtype=np.float32)
    slopes[:n*n] = missing.ravel()
    sea.data.attributes.new('unresolved_slope','FLOAT','POINT').data.foreach_set('value',slopes)
    slopes[:n*n] = fetch.ravel()
    sea.data.attributes.new('wind_exposure','FLOAT','POINT').data.foreach_set('value',slopes)
    animate_swell(sea,fields)
    sand = material('Deep channel',(.193,.184,.141),texture=(.17,.18))
    bed = range(-96,97)
    for j,y in enumerate(bed):
        for i,x in enumerate(bed):
            depth = 10.8+5.1*terrain.fractal(V((x*.046,y*.032,.37)),.85,2,4)
            # Sand-covered basalt benches share the strike of the exposed skerries.
            for cx,cy,bearing,span in reefs:
                dx,dy = x-cx,y-cy
                along = dx*cos(bearing)+dy*sin(bearing)
                cross = dy*cos(bearing)-dx*sin(bearing)
                if abs(cross)<17 and abs(along)<2*span:
                    fault = terrain.fractal(V((along*.12,cross*.23,bearing)),.83,2,3)
                    cross += 2.7*fault+1.13*sin(.39*along+bearing)
                    depth = min(depth,1.39+1.32*(along/span)**2+.071*cross**2+1.46*fault)
            k = len(verts)
            shelf = max(0,(max(abs(x),abs(y))-66)/30)
            verts.append((x,y,SEA-max(1.24,depth)*(1-shelf)-17*shelf))
            if i and j:
                face((k-len(bed)-1,k-len(bed),k,k-1),sand,True)
    # Interpolate the same bottom profile onto the finer moving grid.
    chart = SEA-np.asarray(verts)[:,2].reshape(len(bed),len(bed))
    east = np.array([np.interp(axis,bed,row) for row in chart])
    water_depth = np.full(len(sea.data.vertices),17,dtype=np.float32)
    water_depth[:n*n] = np.array([np.interp(axis,bed,col) for col in east.T]).T.ravel()
    sea.data.attributes.new('water_depth','FLOAT','POINT').data.foreach_set('value',water_depth)
    box((0,0,SEA-17),(1599,1599,.2),sand)
    flush('Seabed')
    world = scene.world = bpy.data.worlds.new('Apricot morning')
    t = world.node_tree
    sky = node(t,'TexSky',-500,0)
    sky.sky_type = 'SINGLE_SCATTERING'
    sky.sun_elevation = radians(10)
    sky.sun_rotation = radians(43)
    sky.sun_size = radians(.54)
    sky.aerosol_density = .062
    sky.sun_intensity = .85
    t.links.new(sky.outputs[0],t.nodes['Background'].inputs[0])
    t.nodes['Background'].inputs['Strength'].default_value = .53
    cloud = bank('Apricot cumulus',.047,(.97,.985,1))
    state = rng.getstate()
    # Each tower grows from a common condensation level within its bank.
    for a,distance,base,count in ((.64,740,139,5),(1.09,820,165,3),(2.06,780,117,7),
                                   (2.48,845,154,4),(4.31,795,112,6),(5.22,810,127,4)):
        d = radial(a)
        base += 44+9*sin(5*a)
        summit = rand(.19,.78)
        oval(d*distance+Z*(base+9),(count*49+151,count*41+125,37),cloud,16)
        flush('Cumulus base')
        for j in range(count):
            t = j/(count-1)
            r = rand(61,91)
            h = r*(.56+.21*sin(j*4+a)+1.14*max(0,1-abs(t-summit)*2.6))
            q = d*(distance+rand(-24,24))+Z.cross(d)*(j-count*.5)*61+Z*(base+.59*h+2*sin(j*3.7+a))
            q += (X*.22+Y*.37+Z.cross(d)*(.36*(t-summit)))*h
            oval(q,(r*(1.39+.42*cos(a+j)),r*(1.58+.34*sin(3*j)),h*(.81+.26*sin(j+a))),cloud,14)
            flush('High cumulus')
            if h>r:
                for side in (-1,1):
                    peak = q+(X*.35+Y*.61)*h+Z*h*(.57+.19*side)+Z.cross(d)*side*r*.69-d*r*.48
                    oval(peak,(r*.84,r*.91,h*.61),cloud,12,.14)
                    flush('Towering cumulus')
    rng.setstate(state)
    return sea


def froth(sea,sources):
    # Paint turbulence directly into the moving sea mesh, with a longer lee wake.
    mesh = sea.data
    field = [0.]*len(mesh.vertices)
    distance = np.full(len(mesh.vertices),9,dtype=np.float32)
    # Sample the incoming sea before any neighbouring source lifts a crest.
    xyz = np.empty(3*len(mesh.vertices),dtype=np.float32)
    mesh.vertices.foreach_get('co',xyz)
    elevation = xyz[2::3]-SEA
    for p,r,strength,plunge in sources:
        fetch = terrain.noise(V((p.x*.43,p.y*.35,2.3)))
        length = ((7.32+1.77*strength+1.94*fetch) if plunge else 3.16+1.84*strength+1.26*fetch)*r
        for j in range(bisect_left(axis,p.y-r*(1.6 if plunge else 1)),bisect_right(axis,p.y+length)):
            dy = axis[j]-p.y
            lee = max(0,dy)/length
            bend = terrain.noise(V((p.x*.29,axis[j]*.51,p.y*.27)))
            mid = p.x+(.38+.41*fetch)*dy+r*lee*(2.6*bend+.68*sin(p.x+8*lee))
            span = r*(1.12+1.47*lee+.46*bend if plunge else 1.12+1.21*lee+.51*bend)
            for i in range(bisect_left(axis,mid-span),bisect_right(axis,mid+span)):
                k = j*len(axis)+i
                cross = (axis[i]-mid)/span
                eddy = terrain.noise(V((axis[i]*1.17-.46*axis[j],axis[j]*.41,p.z)))
                contact = (1-cross*cross)*max(0,1+min(0,dy)/r)
                boil = terrain.noise(V((axis[i]*.72,axis[j]*.74,1.8+eddy)))
                if plunge:
                    # The return current curls around the windward rim of the boil.
                    curl = sin(11*lee+p.x+2.6*boil)
                    cross += (.11+.26*lee)*curl+.14*eddy
                    radius = sqrt((cross+.25*bend+.24*eddy)**2+(dy/r*.81)**2)
                    distance[k] = min(distance[k],sqrt((axis[i]-p.x)**2+dy**2)+.41*eddy)
                    core = max(0,1-radius)
                    lane = abs(cross+.32*eddy+.19*bend)
                    streak = max(0,1-abs(lane-.39-.23*lee)*8)
                    streak += .74*max(0,1-abs(cross+.16*sin(17*lee+p.x)+.27*eddy)*11)
                    amount = strength*contact*(1-lee)**1.12*(.06+.71*core+1.64*streak+.66*boil+.44*eddy)
                    amount = min(1.12,max(1.24*core+.37*max(0,1-abs(radius-.77-.16*bend)*5),amount))
                    lift = -.69*core**2+.93*max(0,1-abs(radius-.68-.13*curl)*4)+.59*boil+.37*eddy
                else:
                    # Breaking fronts follow incoming wave slope, with detached lee patches.
                    slope = (.93*(elevation[k-len(axis)]-elevation[k+len(axis)])+
                             .37*(elevation[k-1]-elevation[k+1]))
                    crest = max(0,min(1.2,.16+3.2*elevation[k]+8*slope))
                    strike = max(0,1-abs(dy/r+.23)*1.37)
                    wake = .34*max(0,boil+.61*eddy-.08)
                    # Return flow splits around the basalt and trails off each shoulder.
                    lane = abs(cross+.24*eddy+.16*bend)
                    wake += .94*max(0,1-abs(lane-.64+.23*lee)*9)
                    fork = lane-.64+lee*(.83+.26*sin(7*lee+p.x))
                    wake += .39*max(0,1-abs(fork)*9)
                    amount = strength*contact*(1-lee)**1.24*(strike*(.63+1.98*crest)+1.08*wake)
                    amount *= max(.04,.54+1.04*boil+.81*eddy)
                    amount += strength*contact*.11*max(0,1-abs(dy/r)*.86)
                    lift = .13+.24*strike*crest+.19*eddy
                if amount>field[k]:
                    dz = lift*(min(1.38,amount)-min(1.38,field[k]))
                    mesh.vertices[k].co.z += dz
                    for key in mesh.shape_keys.key_blocks:
                        key.data[k].co.z += dz
                field[k] = max(field[k],amount)
    # Negative curvature picks compressed crests. Shoaling lowers the breaking threshold.
    n = len(axis)
    z = elevation[:n*n].reshape(n,n)
    dy,dx = np.gradient(z,axis,axis)
    compression = -np.gradient(dx,axis,axis=1)-np.gradient(dy,axis,axis=0)
    depths = np.empty(len(field),dtype=np.float32)
    mesh.attributes['water_depth'].data.foreach_get('value',depths)
    shoal = np.clip(1-depths[:n*n].reshape(n,n)/8,0,1)
    whitecaps = np.clip((compression-.53+.34*shoal-1.76*(.37*dx+.93*dy))*1.9,0,.86)*np.clip(z*7,0,1)*(.043+1.04*shoal**2)
    field = np.asarray(field,dtype=np.float32)
    # Carry breaking crests along the wind, losing bubbles into the trough.
    wake = np.maximum(field[:n*n].reshape(n,n),whitecaps)
    drift = .37+.31*np.sin(1.31*z[:-1,1:]+np.asarray(axis)[1:]*1.7+dy[:-1,1:]*5)
    for _ in range(9):
        carried = wake[:-1,1:]*(1-drift)+wake[:-1,:-1]*drift
        wake[1:,1:] = np.maximum(wake[1:,1:],.84*carried)
    field[:n*n] = wake.ravel()
    mesh.attributes.new('aeration','FLOAT','POINT').data.foreach_set('value',field)
    mesh.attributes.new('plunge_distance','FLOAT','POINT').data.foreach_set('value',distance)
    tree = mesh.materials[0].node_tree
    weight = node(tree,'Attribute',-980,1430)
    weight.attribute_name = 'aeration'
    shear = node(tree,'VectorMath',-1200,1220)
    shear.operation = 'MULTIPLY'
    shear.inputs[1].default_value = (1.27,.79,1)
    wind = node(tree,'VectorRotate',-1440,1220)
    wind.rotation_type = 'Z_AXIS'
    wind.inputs['Angle'].default_value = pi/2-1.19
    tree.links.new(tree.nodes['Surface flow'].outputs[0],wind.inputs['Vector'])
    tree.links.new(wind.outputs['Vector'],shear.inputs[0])
    eddies = node(tree,'TexNoise',-970,1220)
    eddies.inputs['Scale'].default_value = 2.46
    eddies.inputs['Detail'].default_value = 5
    eddies.inputs['Distortion'].default_value = 1.64
    tree.links.new(shear.outputs[0],eddies.inputs[0])
    mask = node(tree,'Math',-710,1290)
    mask.operation = 'MULTIPLY_ADD'
    mask.inputs[1].default_value = .69
    radius = node(tree,'Attribute',-1460,1720)
    radius.attribute_name = 'plunge_distance'
    phase = node(tree,'Math',-1220,1720)
    phase.operation = 'MULTIPLY_ADD'
    phase.inputs[1].default_value = 4.2
    phase.inputs[2].driver_add('default_value').driver.expression = '-frame*.24'
    tree.links.new(radius.outputs['Fac'],phase.inputs[0])
    front = node(tree,'Math',-980,1720)
    front.operation = 'SINE'
    tree.links.new(phase.outputs[0],front.inputs[0])
    decay = node(tree,'MapRange',-1220,1930)
    decay.inputs['From Max'].default_value = 5
    decay.inputs['To Min'].default_value = .24
    decay.inputs['To Max'].default_value = 0
    tree.links.new(radius.outputs['Fac'],decay.inputs[0])
    surge = node(tree,'Math',-730,1720)
    surge.operation = 'MULTIPLY_ADD'
    tree.links.new(front.outputs[0],surge.inputs[0])
    tree.links.new(decay.outputs[0],surge.inputs[1])
    tree.links.new(weight.outputs['Fac'],surge.inputs[2])
    tree.links.new(surge.outputs[0],mask.inputs[0])
    cells = node(tree,'TexVoronoi',-970,980)
    cells.feature = 'DISTANCE_TO_EDGE'
    cells.inputs['Scale'].default_value = 6.3
    tree.links.new(shear.outputs[0],cells.inputs[0])
    flecks = node(tree,'Math',-750,1030)
    flecks.operation = 'MULTIPLY_ADD'
    flecks.inputs[1].default_value = -.65
    tree.links.new(cells.outputs['Distance'],flecks.inputs[0])
    tree.links.new(eddies.outputs[0],flecks.inputs[2])
    tree.links.new(flecks.outputs[0],mask.inputs[2])
    breakup = node(tree,'MapRange',-490,1290)
    breakup.inputs['From Min'].default_value = .508
    breakup.inputs['From Max'].default_value = .89
    tree.links.new(mask.outputs[0],breakup.inputs[0])
    bubbles = node(tree,'BsdfDiffuse',-210,1200)
    bubbles.inputs['Color'].default_value = (.61,.77,.76,1)
    blend = node(tree,'MixShader',320,940)
    coverage = node(tree,'Math',-230,1450)
    coverage.operation = 'MULTIPLY'
    entrained = node(tree,'Math',-480,1510)
    entrained.operation = 'SQRT'
    tree.links.new(weight.outputs['Fac'],entrained.inputs[0])
    coverage.use_clamp = True
    tree.links.new(breakup.outputs[0],coverage.inputs[0])
    tree.links.new(entrained.outputs[0],coverage.inputs[1])
    tree.links.new(coverage.outputs[0],blend.inputs[0])
    tree.links.new(tree.nodes['Principled BSDF'].outputs[0],blend.inputs[1])
    tree.links.new(bubbles.outputs[0],blend.inputs[2])
    # Approximate direct light through the interface without tracing caustics.
    # Preserve volume extinction and block light at foamy crests.
    shadow = node(tree,'MixShader',590,940)
    rays = node(tree,'LightPath',80,560)
    clear = node(tree,'BsdfTransparent',310,640)
    tree.links.new(rays.outputs['Is Shadow Ray'],shadow.inputs[0])
    attenuation = node(tree,'MapRange',-10,770)
    attenuation.inputs['To Min'].default_value = .68
    attenuation.inputs['To Max'].default_value = .07
    tree.links.new(coverage.outputs[0],attenuation.inputs[0])
    tree.links.new(attenuation.outputs[0],clear.inputs['Color'])
    tree.links.new(blend.outputs[0],shadow.inputs[1])
    tree.links.new(clear.outputs[0],shadow.inputs[2])
    tree.links.new(shadow.outputs[0],tree.nodes['Material Output'].inputs['Surface'])
    airlight()


def bedding(q):
    # Vertical joint displacement offsets the beds on opposite sides of a fault.
    fault = .18*q.x+.09*q.y-.041*q.z
    return .43*q.z-.081*q.x+.058*q.y+.14*max(-1,min(1,5*sin(fault)))+.087*terrain.noise(q*.14)+.034*terrain.noise(q*.76)


def fracture(q):
    # Three joint sets cut the same dipping beds on the islands and reefs.
    fold = terrain.noise(q*.19)
    a = .21*q.x+.09*q.y+.063*q.z+.046*fold
    b = -.12*q.x+.26*q.y-.094*q.z+.052*sin(.63*q.x+.24*q.z)
    c = bedding(q)+.17*fold
    diagonal = .217*q.x-.28*q.y+.19*q.z+.08*fold
    crosscut = max(0,.82-abs(diagonal-round(diagonal))*13)
    joint = max(0,1-abs(a-round(a))*11,.82-fold-abs(b-round(b))*12)
    return max(joint*(.68+.61*fold)+.42*crosscut,crosscut,.24+.73*fold-abs(c-round(c))*8)


def crag(p,r,h,wet):
    n = 336 if r>6 else 192
    rows = []
    # Dipping fracture planes terminate at different depths on each outcrop.
    faults = ((.41,-1.28,.73),(.72,1.87,1.13),(.56,3.24,.54)) if r>6 else (
              (.33,2.3,1.05),(.64,-.61,.83))
    blocks = ((-1.93,.57,.61),(-.59,.41,.38),(2.81,.68,.54),(.96,.49,.47)) if r>6 else (
              (-2.42,.31,.84),(-.91,.69,.49),(1.06,.47,.78))
    planes = (V((.68,-.73,.24)),V((-.91,-.41,-.21)),V((.87,.48,.19)),
              V((-.34,-.92,.17)),V((.23,-.91,-.34)))
    for j in range(145):
        depth = 1-j/144
        row = []
        for i in range(n):
            a = tau*i/n
            d = radial(a)
            strike = a+.19*p.x
            offset = depth*r*(X*(-.32 if r>6 else .46)-Y*.15)
            rim = 1+.061*sin(3*a+p.x)+.043*cos(7*a)+.027*sin(13*a-depth)
            buttress = max(0,1-abs(sin(2*strike+.47*sin(3*a)))*1.53)
            foot = max(0,(depth-.62)/.38)
            # Independent scarps end abruptly where joints meet the basal fault.
            if r>6:
                breakline = .54+.19*cos(a+1.84)+.11*sin(3*a)
                retreat = .38+.27*sin(a+.67)-.16*cos(4*a)
            else:
                breakline = .62-.24*cos(a-.42)
                retreat = .49+.31*cos(a+2.46)
            scarp = min(1,max(0,(depth-breakline)*11))
            radius = rim*(1-retreat*scarp)
            radius += depth*(.11*cos(3*strike+.74)-.09*sin(5*a+depth))
            # Steep joints bound projecting slabs, with a shorter broken toe at the gate.
            joint = sin((7 if r>6 else 4)*strike+.93*sin(3*a)+.51*cos(5*a+depth)+.78*depth)
            split = max(0,1-abs(joint)*5.4)*min(1,depth*6)
            radius -= split*(.125+.063*cos(3*strike+depth))
            # A crossing joint set cuts wedge-shaped voids through the lower face.
            oblique = abs(sin(3*strike-2.8*depth+.42*sin(5*a)))
            wedge = max(0,1-4.1*oblique)*min(1,depth*3)
            radius -= wedge*(.043+.11*split)
            if r<6:
                radius += depth*(.21*cos(2*a+.61)-.16*sin(3*a))
                foot *= .38+.61*max(0,cos(a-1.3))
            # An undercut follows the weak layer, disappearing behind the updip spur.
            level = depth-.48-.15*cos(a+.8)+.063*sin(3*strike)
            recess = max(0,1-abs(level)*5.8)*(.5+.5*cos(3*strike+.7))
            radius += .092*depth*cos(a+1.17)-.39*recess
            # Undercut two unequal alcoves along the local dip, leaving their roofs intact.
            for bearing,level,span in ((-1.64,.62,.48),(.34,.39,.31)):
                arc = a-bearing-.064*p.x
                cavity = 1-2*(1-cos(arc))/span**2-((depth-level+.18*sin(arc))/.235)**2
                radius -= .52*max(0,min(1,1.8*cavity))
            radius -= .19*max(0,cos(strike+2.53))**6*min(1,depth*3)
            support = .68+.49*cos(3*strike+.81)+.27*sin(5*a)
            radius += buttress*support*(.11*sin(pi*depth)+.09*foot)
            for level,azimuth,span in faults:
                extent = max(0,1-(1-cos(a-azimuth))/(1-cos(span)))
                delta = depth-level-.61*sin(a-azimuth)
                radius -= extent*(.32*min(1,max(0,delta*23))-.14*max(0,1-abs(delta+.08)*6))
            # Resistant beds project over recesses where steep joints intersect.
            throw = 0
            for bearing,level,span in blocks:
                block = max(0,min(1,2.8*(cos(a-bearing)-cos(span))/(1-cos(span))))
                bed_depth = depth-level+.12*sin(a-bearing)+.037*cos(7*a)
                shelf = max(0,1-abs(bed_depth+.071)*12)
                hollow = max(0,1-abs(bed_depth-.11)*5.7)
                collapse = max(0,sin(bearing*4+strike*5))*min(1,depth*4)
                radius += block*(.115*shelf-.46*hollow-.17*collapse)
                throw += block*min(1,depth*4)*(.49-.91*foot-1.12*collapse)
            # A displaced block retains its outer wall beside a collapsed bay.
            dip = a+(.68 if r>6 else 2.41)+.24*depth
            pier = max(0,min(1,(cos(dip)-.81)*9))
            bay = max(0,min(1,(cos(dip-.92)-.86)*12))
            broken = min(1,max(0,(depth-.24+.09*sin(4*a))*5))
            radius += broken*(.19*pier-.36*bay)
            throw += h*broken*(.21*bay-.14*pier)
            # A transverse fault truncates the keel on one side of each island.
            seam = cos(a-(2.38 if r>6 else -.84))+.24*sin(3*a)-.7
            slab = min(1,max(0,seam*6))*min(1,max(0,(depth-.35)*3))
            radius += slab*(.27-.45*max(0,1-abs(depth-.73+.13*seam)*9))
            throw += h*slab*(.23-.43*foot)
            keel = foot*(.21*buttress+.093*sin(5*strike)+.064*cos(9*a)-.17*wedge)
            if r<6:
                keel += depth**3*(.51*max(0,cos(a+2.17))**4-.19*cos(3*a))
            q = p+offset+d*r*max(.105,radius)-Z*h*(depth+.44*keel)
            slump = max(0,-terrain.noise(q*.21)-.11)*min(1,depth*3)
            q -= (d*r*.34+Z*h*.22)*slump
            # Intersect dipping beds with steep joint planes cut into the same skin.
            for plane in planes:
                excess = (q-p).dot(plane)-r*(.91-.17*depth)
                q -= plane*max(0,excess)*min(1,depth*6)
            q.z += throw+min(1,depth*4)*(.107*(q.x-p.x)-.062*(q.y-p.y)+.35*sin(3*a+p.x))
            if r>6:
                q.z += foot*(.76*sin(3*a+.71)+.32*cos(7*a)-.43*buttress)
                # Preserve relief even below the old common clipping plane.
                spur = max(0,cos(a+1.88))**8+.62*max(0,cos(a+.28))**12
                q.z += foot*(2.05-3.58*spur+1.19*sin(4*a+.7))
                if q.z < -8:
                    excess = -8-q.z
                    q.z = -8-4.1*excess/(4.1+excess)
            # Sample after displacement so a bed continues across adjacent blocks.
            seam = bedding(q)
            bed = seam-round(seam)
            cut = fracture(q)
            erosion = .36*terrain.noise(q*.47)+.13*terrain.noise(q*1.48)+.054*terrain.noise(q*4)
            lip = max(0,1-abs(bed-.17)*6)
            recess = max(0,1-abs(bed+.06)*5)
            outcrop = max(0,min(1,.32+1.6*terrain.noise(q*.27)))
            # Thin friable layers retreat further on the fractured underside.
            lamina = max(0,cos(tau*(3*seam+.13*terrain.noise(q*.58))))**3
            erosion += min(1,depth*6)*((.21+.49*outcrop**2)*(.22*lip-(.36+.54*cut)*recess)
                                       -lamina*(.046+.13*cut+.09*foot))
            # Differential weathering along the grain of the softer beds.
            flake = terrain.fractal(V((q.x*.83,q.y*.83,seam*4.3)),.78,2,3)
            erosion += min(1,depth*5)*(.19+.14*cut)*flake
            q += d*(erosion-min(.61,r*.092)*cut)
            rim_lift = .46*terrain.noise(q*.56)+.21*sin(5*a+p.x)+.18*buttress
            q.z += max(0,1-5*depth)*rim_lift
            row.append(q)
        rows.append(row)
    def stone_band(q):
        # Spray reaches the deeply jointed rear wall below both spillways.
        if q.y>8 and abs(abs(q.x)-5)<3.4+terrain.noise(q*.58) and q.z<-.32:
            if fracture(q)+.17*(q.y-8)>.51:
                return wet
        if fracture(q)>.59 and terrain.noise(q*.24)>.16+.029*q.z and q.z<-.5:
            return wet
        if q.z>-.53*h and fracture(q)>.49 and terrain.noise(q*.53)>.11:
            return moss
        if fracture(q)>.74:
            return rock[2]
        bed = bedding(q)
        if abs(bed-round(bed))<.058 and terrain.noise(q*.27)>-.19:
            return rock[2]
        if .11<bed-round(bed)<.25 and terrain.noise(q*.24)>-.18:
            return rock[3]
        return rock[1 if .38*sin(bed*2.19)+1.43*terrain.noise(q*.23)>.42 else 0]
    def cliff_finish(j,i):
        q = rows[j][i]
        # Track runoff down the two faces below a notch in the cap.
        slot = rows[-1][i].z-p.z
        channel = slot+.14*sin(.81*q.z+tau*i/n)+.17*terrain.noise(q*.49)
        if channel<-.12 and fracture(q)>.25:
            slope = (rows[j][(i+1)%n]-q).cross(rows[j+1][i]-q).normalized().z
            if slope>.61:
                return moss if j>64 else rock[3]
            if slope>-.43:
                return wet if channel<-.24 else rock[3]
        return stone_band(q)
    loft(rows,cliff_finish,True)
    # Blend the broken perimeter into a level foundation under the buildings.
    rim_start = len(verts)-n
    inner = len(verts)
    verts.extend(p+(q-p)*.81-Z*(q.z-p.z)*.81 for q in rows[-1])
    faces[-1] = tuple(range(inner,inner+n))
    indices[-1] = slots.setdefault(grass,len(slots))
    # Close the soffit around an off-axis spine of resistant rock.
    floor = faces[-2]
    center = sum(rows[0],V((0,0,0)))/n+X*(.087*r)-Z*(h*(.24 if r>6 else .32))
    # Follow weaker beds into the soffit instead of converging on a flat fan.
    cap = len(faces)-2
    for step in range(1,19):
        t = step/19
        start = len(verts)
        for idx in reversed(range(n)):
            q = rows[0][idx].lerp(center,t)
            seam = bedding(q)
            hollow = max(0,1-abs(seam-round(seam))*4)*(.42+fracture(q))
            q.z += sin(pi*t)*(hollow*1.68+1.54*terrain.noise(q*.47)-.81)
            verts.append(q)
        ring = tuple(range(start,start+n))
        for i,a in enumerate(floor):
            q = verts[ring[i]]
            face((a,floor[(i+1)%n],ring[(i+1)%n],ring[i]),
                 stone_band(q),True)
        floor = ring
    faces[cap] = floor
    def wedge(origin,u,length,width,height,rings,steps):
        # Taper both ends into the rock. Cut joints before moving the skin inward.
        v = Z.cross(u)
        grid = []
        cuts = []
        for j in range(rings+1):
            t = j/rings
            radius = (.61+.39*min(1,t*6,(1-t)*7.2))*(.81+.21*t)
            row,depths = [],[]
            for k in range(steps):
                a = tau*k/steps
                flank = u*(length*cos(a))+v*(width*sin(a))
                # Clip the elliptical section to long, planar column faces.
                support = max(abs(cos(a)),abs(sin(a)),abs(cos(a+.83))*.93)
                flank *= radius*(.81+.057*cos(3*a+origin.x))/(.43+.57*support)
                q = origin+flank+u*(length*.34*(.6-t))+Z*(height*t)
                q.z += (.081*flank.x-.058*flank.y)/.43
                cut = min(1,fracture(q))
                bed = bedding(q)
                notch = max(0,1-abs(bed-round(bed))*5)
                recess = .31*cut+.057*notch+.11*terrain.noise(q*.72)+.072*terrain.noise(q*2.3)
                q -= flank.normalized()*min(width*.48,1.52)*radius*recess
                row.append(q)
                depths.append(cut)
            grid.append(row)
            cuts.append(depths)
        loft(grid,lambda j,k: wet if cuts[j][k]>.72 else stone_band(grid[j][k]),True)
        return grid,cuts

    # Fractured caps project beyond the recessed bed, with roots hooked over the lip.
    ledges = ((-.46,86,3.1),(-2.29,69,2.5),(2.87,103,2.8),(-1.11,53,1.72),(-2.76,105,1.41)) if r>6 else ((-1.82,74,2.1),(.28,92,1.68))
    for a,j,span in ledges:
        i = round(a*n/tau)%n
        d = radial(a)
        side = Z.cross(d)
        seat = rows[j][i]
        slab,_ = wedge(seat-Z*(.41*span),d,span,.74*span,.61*span,12,32)
        grip = [rows[-1][i],rows[(144+j)//2][i],seat+Z*(span*.24),
                slab[10][0]+Z*.12,slab[8][0]+d*.11,slab[5][0],slab[2][0]]
        limb(grip,[.57,.49,.36,.27,.19,.12,.055],13)
        for k in (-1,1):
            tube([grip[3],grip[4]+side*k*.32,grip[5]+side*k*.51,
                  grip[6]+side*k*.42-Z*.58],[.12,.083,.046,.006],oak,6,.17)
    # Cross-cutting wedges overlap the cliff and break through its soffit.
    spurs = [(-11,-5,5.4,3.8,-.42,-7.1),(-6,-9,4.7,3.1,.74,-8.2),
             (9,-5,6.8,3.7,.36,-5.7),(5,7,5.6,4.1,-.89,-7.8)] if r>6 else [
             (-2.7,-1,3.47,1.32,.39,-3.7),(1.91,-1.1,1.46,1.63,-.71,-8.8)]
    for x,y,length,width,bearing,bottom in spurs:
        u = radial(bearing)
        origin = p+V((x,y,bottom))
        grid,cuts = wedge(origin,u,length,width,-.84-bottom,48,96)
        # Chips rest on the upward-facing lips of recessed joints.
        for j in range(5,43,3):
            for k in range(j%7,96,7):
                q = grid[j][k]
                if cuts[j+1][k]<.54 or (q-grid[j+1][k]).dot(radial(bearing+tau*k/96))<.19:
                    continue
                size = .09+.17*cuts[j+1][k]
                loft([[q+radial(a*tau/5+k)*size*w*(1+.28*sin(a+j))+Z*size*(z+.16*cos(a))
                       for a in range(5)] for z,w in ((-.34,.76),(.21,1),(.58,.43))],rock[(j+k)%4])
        # Follow connected grooves on the exposed side, burying the root at its head.
        outward = round(96*(atan2(y,x)-bearing)/tau)
        for start in (-13,0,11):
            k = outward+start
            path = []
            for j in range(39,7,-2):
                k = max(range(k-2,k+3),key=lambda m: cuts[j][m%96]-.11*abs(k-m))
                q = grid[j][k%96]
                path.append(q+radial(bearing+tau*k/96)*(-.19 if j==39 else .11-.21*cuts[j][k%96]))
                if j%8==3 and cuts[j][k%96]>.45:
                    for m in range(3):
                        reach = radial(k+m*2.4)*(.27+.13*m)-Z*(.63+.34*m+.28*cos(j+k))
                        tube([q,q+reach*.43+Y*.16,q+reach,q+reach-Z*.46],[.061,.039,.018,.003],oak,5,.16)
            tube(path,[.026+.23*(1-j/16)**1.4 for j in range(16)],oak,8,.17)
    # Seat loose flakes on upward-facing shelves below open joints.
    debris = Random(n)
    for j in range(8,138,2):
        for i in range(0,n,3):
            q = rows[j][i]
            if fracture(rows[j+4][i])<.62 or (q-rows[j+1][i]).dot(radial(tau*i/n))<.11:
                continue
            for k in range(debris.randrange(1,5)):
                seat = q.lerp(rows[j][(i+1)%n],debris.random())
                size = debris.uniform(.032,.145)
                loft([[seat+radial(a*1.257+i)*size*w*debris.uniform(.69,1.23)+Z*size*z
                       for a in range(5)] for z,w in ((-.4,.84),(.23,1),(.67,.52))],rock[k%3])
    # Broken column bundles grow out of the soffit, along the surviving spurs.
    for i in range(3,n,13):
        a = tau*i/n
        spur = .5+.31*cos(3*a+p.x)+.22*sin(7*a)
        if spur<.54 or terrain.noise(rows[0][i]*.32)<-.13:
            continue
        seat = rows[0][i].lerp(center,.13+.19*cos(4*a)**2)
        width = r*(.082+.066*spur)
        drop = max(.21,min(seat.z-SEA-2.42,h*spur*(.23+.36*sin(i)**4)))
        column,_ = wedge(seat-Z*drop,radial(a),width,.81*width,1.83*drop,16,24)
        if spur>.78:
            # Angular spalls hang just below the fractured toe.
            toe = column[2][0]
            size = width*(.29+.13*cos(i))
            chip = toe+Z*size*.23+radial(a)*width*.09
            loft([[chip+radial(k*tau/5+a)*size*w*(1+.24*sin(k+i))+Z*size*(z+.19*cos(k))
                   for k in range(5)] for z,w in ((-1,.39),(.33,1),(.78,.71))],rock[i%3])
        if spur>.68:
            toe = column[2][0]
            root = [rows[42][i],rows[19][i],rows[0][i],column[7][0],toe,
                    toe+X*.31+Y*.12-Z*.87,toe+X*.14+Y*.29-Z*(1.75+.59*cos(i))]
            tube(root,[.43,.34,.29,.24,.18,.106,.009],oak,8,.14)
            braid = [q+radial(2.72*j+a)*(.28-.033*j) for j,q in enumerate(root)]
            tube(braid,[.21,.18,.16,.14,.095,.051,.006],oak,7,.19)
            for k in range(2+i%4):
                base = root[3].lerp(toe,.19+.18*k)
                down = radial(2.4*k+a)*(.38+.21*cos(i+k))-Z*(.86+.62*sin(i+4*k))
                tip = base+down
                tube([base,base+down*.47+Y*.18,tip,tip-Z*.37+X*.13],
                     [.064,.045,.022,.003],oak,5,.18)
            for side in (-1,1):
                tube([toe,toe+X*side*.36-Z*.39,toe+X*side*.29+Y*.23-Z*(1.34+.54*sin(i+side))],
                     [.082,.043,.005],oak,5)
    state = rng.getstate()
    for i in range(n):
        j = (i+1)%n
        cover = terrain.noise(rows[-1][i]*.56)
        face((rim_start+i,rim_start+j,inner+j,inner+i),grass if cover>.04 else moss if cover>-.24 else soil,True)
        if cover>-.18 and i%3==0:
            base = rows[-1][i].lerp(verts[inner+i],rand(.06,.47))
            oval(base,(rand(.16,.55),.29,rand(.09,.39)),moss if cover<.21 else grass,6,.32)
    for i in range(5,n,13):
        w = r*(.078+.042*sin(i+p.x))
        for k in range(5):
            root = rows[-1][(i+k)%n]
            oval(root,(.22+w*.15,.34,.13+.18*cos(i+k)**2),moss if k<3 else rock[1],6)
    rng.setstate(state)
    if r<6:
        for i in range(194):
            q = p.lerp(rows[-1][round(i*2.4*n/tau)%n],rand(.78,.98))
            oval(q,(.22,.17,rand(.06,.34)),moss if i%4 else grass,5,.28)
    for i in range(0,n,5):
        d = radial(i*tau/n)
        side = Z.cross(d)
        if terrain.noise(rows[-1][i]*.49)+.39*fracture(rows[-9][i])<.21:
            continue
        seam = [rows[-9][(i+k)%n] for k in range(-3,4)]
        tube(seam,[.01,.07,.13,.17,.11,.05,.01],moss,6)
        root = [rows[j][i]+d*.12 for j in (-1,-6,-10,-15,-20)]
        # Find a real joint on the eroded surface and bury the root tip in it.
        depth = round(144*rand(.41,.81))
        joint = max(range(i-5,i+6),key=lambda k: sum(fracture(rows[-j][k%n]) for j in (depth,depth-9,depth-18)))
        girth = 1.54+1.32*max(0,cos(i*.43))
        widths = [.29,.24,.19,.144,.097]
        for k in range(1,9):
            t = k/8
            row = rows[-round(20+(depth-20)*t)]
            col = round(i+(joint-i)*t)
            fissure = max(range(col-1,col+2),key=lambda m: fracture(row[m%n]))
            root.append(row[fissure%n]+d*(.12+.085*sin(i+8*t)-.31*t**3))
            widths.append(.119-.109*t**1.6)
        if r>6 and girth>2 and d.y>-.87:
            # Carry the crown load from the buried root plate over the eroded rim.
            plate = (root[0]-p)*.27+p
            plate.z = -.14
            shoulder = plate.lerp(root[0],.69)+Z*.29
            limb([plate,shoulder]+root,[.86,.78]+[w*girth for w in widths],13)
            for sign in (-1,1):
                trace = [root[5]]
                for k in range(6,12):
                    row = rows[-round(20+(depth-20)*(k-4)/8)]
                    trace.append(row[(i+sign*(k-5))%n]+d*(.09-.24*(k==11)))
                tube(trace,[.135,.11,.087,.061,.043,.022,.004],oak,6,.13)
        else:
            limb(root,[w*girth for w in widths],11)
        # Lateral roots turn along the exposed joint beneath the overhang.
        if depth>69:
            fork = [root[-3],root[-2]]
            for k in range(1,7):
                j = (joint+k*(1 if i%2 else -1))%n
                fork.append(rows[-depth+9-k][j]+d*(.16-.009*k*k))
            tube(fork,[.093,.074,.061,.05,.042,.032,.02,.005],oak,6,.12)
            for branch in (2,4,6):
                tendril = [fork[branch]]
                col = joint+branch*(1 if i%2 else -1)
                for step in range(1,10):
                    row = rows[-depth+10-branch-2*step]
                    col = max(range(col-1,col+2),key=lambda m: fracture(row[m%n]))
                    tendril.append(row[col%n]+d*(.085-.0014*step**2))
                tube(tendril,[.032*(1-j/10)**1.4 for j in range(10)],oak,5)
        for strand in range(4+i%7):
            path = [root[2+strand%3]+side*((.42*sin(t*7+strand)+.16*(strand-2))*t)+d*(.24*t+.13*sin(t*9)*t)
                    -Z*h*t*(.24+.51*cos(i+strand)**2) for t in (j/9 for j in range(10))]
            tube(path,[(.116 if strand==0 else .062)*(1-j/9.4)**1.23 for j in range(10)],oak,6)
            for j in (3,6):
                fork = side*(.47*cos(i+strand+j))+d*.26
                tube([path[j],path[j+1]+fork,path[j+2]+fork*1.24-Z*.54],
                     [.024,.016,.003],oak,4)
                bud = path[j+1]+fork
                tube([bud,bud-fork*.31-Z*.24,bud-fork*.65-Z*.68],[.013,.007,.001],oak,4)
        for k in (2,4,5):
            b = root[k]
            tube([b,b+side*.38-Z*.43,b+side*.56-Z*h*.21,b+side*.41-Z*h*.33],
                 [.067,.043,.025,.005],oak,6,.16)


def close_sheet(first, offsets, water):
    # Duplicate the wetted skin and close only exposed edges, including torn margins.
    count = len(offsets)
    # Thin both faces toward perforations so torn rims don't read as cut slabs.
    skin = verts[-count:]
    verts.extend(q-offset for q,offset in zip(skin,offsets))
    rim = set()
    materials = list(slots)
    for index in range(first,len(faces)):
        quad = faces[index]
        face(tuple(k+count for k in reversed(quad)),materials[indices[index]],True)
        for a,b in zip(quad,quad[1:]+quad[:1]):
            if (b,a) in rim:
                rim.remove((b,a))
            else:
                rim.add((a,b))
    for k in {v for edge in rim for v in edge}:
        verts[k+count] = verts[k].lerp(verts[k+count],.31)
    for a,b in rim:
        face((b,a,a+count,b+count),water,True)


def islands(sea):
    group('02 • Hanging gardens')
    wet = material('Basalt intertidal',(.031,.035,.034),.24,(2,.037))
    crag(V((0,0,0)),14,8.65,wet)
    flush('Main island crag')
    crag(V((-27,-4,1)),4.6,6,wet)
    flush('Sky-Gate crag')
    for side in (-1,1):
        for k in range(3):
            c = V((side*(8.5+k*.32),5.6,.24+k*.45))
            r = 3.45-k*.63
            rod(c-Z*.3,c+Z*.18,r,rock[1],26)
            rod(c+Z*.18,c+Z*.29,r+.04,grass,26)
    flush('Strata, rootlets and moss')
    sources = []
    sea_points = sea.data.vertices
    def clearance(q):
        ix = bisect_left(axis,q.x)-1
        iy = bisect_left(axis,q.y)-1
        tx = (q.x-axis[ix])/(axis[ix+1]-axis[ix])
        ty = (q.y-axis[iy])/(axis[iy+1]-axis[iy])
        k = iy*len(axis)+ix
        z0 = sea_points[k].co.z*(1-tx)+sea_points[k+1].co.z*tx
        k += len(axis)
        z1 = sea_points[k].co.z*(1-tx)+sea_points[k+1].co.z*tx
        return q.z-z0*(1-ty)-z1*ty
    for i in range(30):
        # Follow short submerged ridges with smaller satellite rocks.
        if i%3==0:
            cx,cy,bearing,span = reefs[(i//3)%len(reefs)]
            reef = V((cx,cy,SEA+.04))+radial(bearing)*span*((-.81,-.17,.89)[i//12]+rand(-.32,.32))
            q = reef.copy()
        else:
            q = reef+radial(bearing+.26*sin(i))*rand(1.9,8.2)*(1 if i%3==1 else -1)
        r = rand(1.4,3.4)*(1 if i%3==0 else .54+.21*sin(i*1.9))
        if -71<q.y<-24 and -22<q.x<24:
            q.x += 26 if q.x>=0 else -26
        # Keep stacks outside the projected gap from the waterline camera.
        under_island = abs(q.x+3-.03*(q.y+118))<.155*(q.y+118)+6
        if i%3 and (q-reef).length<8:
            # A partly drowned spine links each satellite to its parent stack.
            along = (q-reef).normalized()
            across = Z.cross(along)
            for j in range(1,5):
                seat = reef.lerp(q,j/5)-Z*(.32+.33*sin(i+j*1.6))
                if clearance(seat)>-.33:
                    sources.append((seat,.86+.24*cos(i+j),.83,False))
                loft([[seat+along*dx+across*dy+Z*(z+.19*dx-.11*dy+.12*sin(i+j+dx*3))
                       for dx,dy in ((-w,-.62),(.63,-w),(w,.05),(.52,w),(-w,.48))]
                      for z,w in ((-1.64,1.54),(-.09,1.23),(.27,.94))],wet)
        aspect = .87+.53*sin(i*2.3)
        height = .16+1.25*(.5+.5*cos(i*1.71))**1.6
        if under_island:
            height *= .23
        for k in range(1+i%4):
            b = q+radial(i*1.35)*r*.53*k
            w = r*(1-.18*k)
            rows = []
            # Wave-planed benches, tilted caps and occasional surviving needles.
            cap = (.68,.41,.12,.55,.79)[(i+2*k)%5]
            for z,scale in ((-12,2.19),(-2.4,1.75),(-1.07,1.39),(-.54,1.09),
                            (0,.84),(.28,.79),(.39,.97),(.4+w*height*.3,.81),
                            (.41+w*height*.62,.73),(.42+w*height*.74,.79),(.45+w*height,.45+.22*sin(2.67*i+k)),
                            (.49+w*height*1.13,.26),(.53+w*height*1.18,.087)):
                if z>.39:
                    scale = max(scale,cap+.08*sin(z*5+i))
                    z = .39+(z-.39)*(1.16-.89*cap)
                row = []
                for m in range(32):
                    a = m*tau/32
                    d = radial(i*2.4)*cos(a)+radial(i*2.4+pi/2)*aspect*sin(a)
                    q0 = b+d*w*scale*(1+.14*cos(3*a+i)+.085*sin(7*a+k))+Z*z
                    plane = radial(i*2.4+k*.71)
                    q0 -= plane*max(0,(q0-b).dot(plane)-.57*w+.31*z)
                    q0 += radial(i*1.8)*max(-1,z)*(.28+.29*sin(i+k))
                    bed = bedding(q0)
                    ledge = max(0,1-abs(bed-round(bed)-.17)*6)
                    q0 += d*(.13*terrain.noise(q0*2)+min(w,1)*(.23*ledge-.26*fracture(q0)))
                    if z< -7:
                        q0.z = SEA-12
                    else:
                        q0.z += (.13+.24*sin(i))*(q0.x-b.x)-.12*cos(i)*(q0.y-b.y)+.095*sin(5*a+i)
                        q0.z += max(0,z)*(.23*cos(a+i)+.11*terrain.noise(q0*.74))
                    if z>.44:
                        q0.z += min(z-.44,w)*(.13*sin(3*a+i)+.17*terrain.noise(q0*1.41))
                    row.append(q0)
                rows.append(row)
            loft(rows,lambda j,m: wet if j<8 else rock[2 if fracture(rows[j][m])>.72 else (k+i)%4],True)
            # Windward teeth break first. Only exposed headlands shed long wakes.
            for m in range(0,32,2):
                for lower,upper in zip(rows,rows[1:]):
                    lo,hi = clearance(lower[m]),clearance(upper[m])
                    if lo<=0<hi:
                        bite = lower[m].lerp(upper[m],-lo/(hi-lo))
                        break
                else:
                    continue
                normal = (bite-b).normalized()
                exposure = .42-.41*normal.y-.16*normal.x+.45*terrain.noise(bite*.93)
                exposure *= .69+.32*sin(i*4.1)+.23*cos(k*2.3+i)
                if exposure>.44:
                    sources.append((bite,.58+.43*w,min(1.12,1.41*exposure),False))
    flush('Tidal skerries')
    # Separate coastal catchments in metres. Each grid extends below sea level
    # on all four edges so the coves are cut by the actual ocean surface.
    coast = Random(905)
    scree = material('Talus',(.167,.143,.117),texture=(.28,.19))
    scrub = material('Coastal scrub',(.054,.084,.047),texture=(.64,.21))
    for layer,color in enumerate(((.071,.096,.079),(.116,.143,.153),(.171,.205,.238))):
        stone = material('Coastal massif %d'%layer,color,texture=(.13,.24))
        for i in range((10,15,19)[layer]):
            angle = 2.4*i+layer*1.83+coast.uniform(-.19,.19)
            center = radial(angle)*coast.uniform(*((198,279),(307,416),(470,586))[layer])
            along = radial(angle+coast.uniform(.76,2.32))
            across = Z.cross(along)
            length = coast.uniform(63,126)+layer*23
            width = coast.uniform(49,92)+layer*13
            relief = coast.uniform(*((19,46),(34,76),(28,54))[layer])
            saddle = coast.uniform(-.51,.51)
            bench = .5+.5*sin(i*4.61+layer)
            length *= .92+.42*bench
            nx,ny = ((164,112),(132,92),(98,68))[layer]
            for j in range(ny+1):
                v = 2*j/ny-1
                for k in range(nx+1):
                    u = 2*k/nx-1
                    q = center+along*(u*length)+across*(v*width)
                    fold = terrain.noise(q*.017)
                    ridge = v+.32*fold+.21*saddle*u+.17*sin((3+4*bench)*u+i)
                    valley = abs(u-saddle+.26*v+.11*fold)
                    spur = terrain.fractal(q*.028,1.13,2,5)
                    envelope = (1-u*u)*(1-v*v)
                    crown = max(0,1-abs(ridge)**(1.19+1.28*bench)-.43*(u+saddle)**2)
                    crown *= 1-.53*max(0,1-(valley*2.9)**2)**3
                    # Tributaries converge downslope on each side of the divide.
                    drainage = u+.18*v+.087*fold+.048*abs(ridge)
                    tributary = terrain.noise(V((drainage*12,abs(ridge)*3,fold+i)))
                    channel = abs(tributary+.31*spur+.17*fold)
                    run = min(1,abs(ridge)*5)
                    incision = max(0,1-1.95*channel)**2*run*(.69+.31*sin(4*u+i))
                    ribs = abs(terrain.fractal(q*.091,.78,2.14,3))
                    fault = sin(12*u+3*ridge+4*fold+i)
                    flute = abs(terrain.noise(V((drainage*9,ridge*2,layer+.34))))
                    crown -= .087*flute*(.25+run)
                    crown += .061*fault*(1-.63*run)
                    # Broad ravines cut across the divide before narrower tributaries join.
                    ravine = max(0,1-abs(u+.36*fold+.23*v+.39*sin(i*3.7))*6)
                    crown -= .13*incision+.024*ribs+.057*abs(spur)+.23*ravine
                    crest = crown+.32*fold+.16*spur-.072*abs(fault+.48*flute)
                    if i%5==2:
                        crest -= .24*min(1,max(0,16*(ridge-.29+.14*fold)))
                    cap = .49+.11*sin(3*u+i)+.11*fold+.055*spur+.14*u*saddle
                    height = relief*envelope*(crest-sqrt(bench)*max(0,crest-cap))-6
                    # Offset subsidiary ridges overlap the main face and bury gully mouths.
                    foot = abs(v-.51*cos(i*pi)-.19*spur+.12*u)
                    spur_height = .33-.68*foot+.14*sin(8*u+i)+.24*fold-.062*ribs
                    height = max(height,relief*envelope*spur_height-4)
                    # A low continuous talus apron buries the mouths of the gullies.
                    apron = envelope*(5.7+3.4*fold+1.6*spur+.61*ribs-1.1*incision)-2
                    idx = len(verts)
                    verts.append(q+Z*(SEA+max(height,apron)))
                    if j and k:
                        face((idx-nx-2,idx-nx-1,idx,idx-1),
                             scree if layer<2 and height<apron+1.7 else
                             scrub if layer==0 and height<21+16*fold+9*spur and incision<.22 else stone,True)
    flush('Distant headlands')
    fringe = falls.copy()
    fringe.name = 'Feathered stream edges'
    edge = fringe.node_tree.nodes['Principled BSDF'].inputs
    edge['Base Color'].links[0].from_node.inputs[6].default_value = (.31,.52,.53,1)
    edge_transmission = edge['Transmission Weight'].links[0].from_node
    edge_transmission.inputs['To Min'].default_value = .88
    edge_transmission.inputs['To Max'].default_value = .64
    alpha = edge['Alpha']
    fade = alpha.links[0].from_node
    fade.inputs['To Min'].default_value = .065
    fade.inputs['To Max'].default_value = .38
    aerated = material('Entrained whitewater',(.47,.62,.61),.26,(9,.019))
    aerated.node_tree.nodes['Principled BSDF'].inputs['IOR'].default_value = 1.333
    aerated.node_tree.nodes['Principled BSDF'].inputs['Alpha'].default_value = .96
    lip_y = 15.1
    cataracts = [(-5,3.62,6.1,-1.43),(5,1.65,3.25,2.94)]
    for x,width,reach,drift in cataracts:
        hit = .41 if x<0 else .66
        # Impact power scales with channel area and head lost below the shelf.
        power = sqrt(width/3.38)*(1-hit**2)
        mist = bank('Plunge spray',.216*(.38+1.12*power),(.75,.91,1))
        turbulence = .34 if x<0 else .19
        # Two constant-gravity flights, with momentum lost at the shelf.
        launch = 1.15 if x<0 else .62
        def collision(u):
            return hit+.046*sin(4*u+x)+.018*sin(11*u-x)
        def stream(u,t):
            twist = sin(15*u+9*t+x+.72*sin(19*t+u*6))
            flow = 1+.064*sin(6*u+x)+.029*cos(17*u-x)
            return V((x+width*u*(1-.26*t)+drift*.38*t+turbulence*t*twist,
                      lip_y+reach*.57*t*flow+(.39*sin(5*u+x)+.16*sin(13*u+x))*(1-t)+turbulence*t*twist,
                      .16+(.16*sin(11*u+x)+.09*cos(22*u))*(1-t)-14.65*t*t+.22*sin(8*u+x)*min(1,t/hit)))
        for i in range(7):
            u = (i-3)/3
            b = stream(u,collision(u))
            toe = b-Y*(.31+.31*sin(i*3+x))-Z*(.14+.29*cos(i+x))
            rows = [[toe+V((dx*width*.31,dy+shift,z+.14*sin(i+dx*2)))
                     for dx,dy in ((-1,-7),(1,-7),(1,.04),(.28,.48),(-.92,.26))]
                    for shift,z in ((-2,-2.14),(-.16,-.48),(.19*cos(4*i+x),.29+.18*sin(i+x)))]
            loft(rows,wet)
        ledges = BVHTree.FromPolygons(verts,faces)
        flush('Fractured spill ledges')

        @lru_cache(None)
        def impact(u):
            # Follow the curved flight and wrap grazing streams around the nearest tooth.
            start = stream(u,hit-.16)
            for j in range(1,9):
                stop = stream(u,hit-.16+.04*j)
                point,_,_,_ = ledges.ray_cast(start,stop-start,(stop-start).length)
                if point is not None:
                    return point
                start = stop
            return ledges.find_nearest(stream(u,collision(u)))[0]
        oval(stream(0,collision(0))+X*.62+Y*.39,(width*1.64,1.61,1.28),mist,12)
        flush('Shelf spindrift')
        oval(stream(0,collision(0))+V((drift*.51+1.32,reach*.27,-4.1)),(width*1.46,2.67,2.65),mist,10)
        flush('Windblown cataract mist')
        def feeder(u,t):
            q = stream(u,0)
            q.y -= 6.8*t
            q.x += t*(.84*sin(5*t+x)+u*.48*cos(7*t+x))
            q.z += t*(.46+.061*sin(14*u-10*t))
            return q
        # Follow the same meander under the refracting water, down to the crag.
        bed = []
        for j in range(11):
            row = [feeder(1-k/8,j/10)-Z*(.18+.16*sin(pi*k/16)) for k in range(17)]
            row.extend([row[-1]-Z*1.38+X*.24,row[0]-Z*1.57-X*.31])
            bed.append(row)
        loft(bed,wet)
        # Slate banks trace the feeder channels out to the spillway.
        for sign in (-1,1):
            bank_path = [feeder(sign,j/9)+X*sign*.14-Z*.08 for j in range(10)]
            tube(bank_path,[.31+.09*sin(j*2+x) for j in range(10)],rock[2],7,.15)
            tube([q+Z*.23 for q in bank_path],.105,moss,6)
        flush('Spillway banks')
        # Keep the channel and upper sheet welded until the first shelf.
        for j in range(13):
            u = j/6-1
            lip = stream(u,0)
            w = width*(.092+.047*cos(7*j+x))
            oval(lip-Y*.14-Z*(.14+.11*sin(j*4+x)),(w,.45,.21),wet,7,.26)
        flush('Notched spillway lip')
        edges = (-1,-.58,.09,.53,1) if x<0 else (-1,-.39,.46,1)
        # Boulder splits continue upstream as streaks of entrained bubbles.
        for i,u in enumerate(edges[1:-1]):
            b = feeder(u,.29+.12*sin(4*i+x))
            oval(b-Z*.086,(.14+.08*cos(i),.36,.17),wet,7,.17)
            for side in (-1,1):
                trail = [feeder(u+side*(.17+.045*sin(j+i))/width,
                                (.29+.12*sin(4*i+x))*(1-j/9))+Z*.024 for j in range(10)]
                tube(trail,[.046*(1-j/10) for j in range(10)],aerated,5)
        flush('Churning feeder riffles')
        seam = {}
        phases = []
        offsets = []
        for i,(left,right) in enumerate(zip(edges,edges[1:])):
            for j in range(-10,25):
                ids = []
                for k in range(9):
                    u = left+(right-left)*k/8
                    q = feeder(u,-j/10) if j<0 else stream(u,collision(u)*j/24)
                    if j>0:
                        q += (impact(u)-stream(u,collision(u)))*(j/24)**3
                    if k==0 and i:
                        ids.append(seam[j])
                    else:
                        ids.append(len(verts))
                        verts.append(q)
                        f = max(0,j/24)
                        offsets.append((Z*(1-f)+Y*f).normalized()*(.29+.067*sin(11*u+x))/(1+1.8*f))
                    if j>-10 and k:
                        # Slots open downstream of submerged teeth, never across the feeder.
                        if k in (1,8) and j>16+4*sin(19*u+x+.27*j) and cos(27*u+x+.34*j)>.32:
                            continue
                        m = fringe if abs(u)>.94 or (j>8 and k in (1,8)) else falls
                        if j>0 and abs(k-4.5+.7*sin(j*.32+x))<1.24:
                            m = aerated
                        elif j<=0 and abs(u)>.81 and sin(21*u+j*.43+x)>.32:
                            m = aerated
                        face((previous[k-1],ids[k-1],ids[k],previous[k]),m,True)
                seam[j] = ids[-1]
                previous = ids
        close_sheet(0,offsets,fringe)
        phases.extend([0.]*len(verts))

        # Individual spillway teeth divide the flow. The second jet strikes a lower shelf.
        spray = Random(103+int(x))
        landings = []
        strikes = []
        for i,(left,right) in enumerate(zip(edges,edges[1:])):
            u = (left+right)/2
            lip = impact(u)
            breadth = width*(right-left)*(.59 if x<0 else .54)
            velocity = X*(drift*.48+.62*sin(i*4+x))+Y*(reach*.46+.61*cos(i*3))-Z*launch
            if x<0 and i in (1,3):
                flight = .34 if i==3 else .61
                strike = lip+velocity*flight-Z*(4.905*flight**2)
                rebound = Y*3.72-X*1.68+Z*.86
                if i==3:
                    rebound = X*2.13+Y*1.49+Z*.32
                strikes.append(strike)
                arcs = [(lip,velocity,flight),(strike,rebound,None)]
            else:
                arcs = [(lip,velocity,None)]
            for flight_index,(origin,v,duration) in enumerate(arcs):
                start_vertex = len(verts)
                duration = duration or (v.z+sqrt(v.z**2+19.62*(origin.z-SEA+.92)))/9.81
                end = origin+v*duration-Z*(4.905*duration**2)
                first = len(faces)
                offsets = []
                # Resolve each flight by drop and nozzle width.
                rows = max(12,round((origin-end).length/.15))
                cols = max(5,round(2*breadth/.069))
                phase = spray.uniform(0,tau)
                breakup = (.14 if x<0 else .085)+.05*cos(phase)
                discharge = (.98 if x<0 else .81)*(1+.21*cos(3*i+x))*(.74 if flight_index else 1)
                for j in range(rows+1):
                    f = j/rows
                    sec = f*duration
                    center = origin+v*sec-Z*(4.905*sec**2)
                    speed = (v-Z*(9.81*sec)).length
                    strain = min(1,v.length/speed)
                    span = breadth*strain**.22*(1+.15*sin(13*f+phase))
                    # The wind accelerates detached edges faster than the dense core.
                    shear = sec**2*(.67-.32*discharge)
                    for k in range(cols+1):
                        side = 2*k/cols-1
                        lane = 6*side+phase
                        q = center+X*(span*side+sec*(.14*side+.085*sin(lane+2*f)))
                        q += Y*(.09*side**2+.071*sin(lane+11*f)+sec*.24*cos(lane))
                        q += (X*.48+Y*.82)*shear*(.42+side**2+.21*sin(3*lane+9*f))
                        q.z += .09*f*cos(lane+18*f)
                        # Fit the entire inlet to the toothed shelf, tapering to free flight.
                        if flight_index==0 and f<.36:
                            inlet = impact(left+(right-left)*k/cols)
                            q = q.lerp(inlet+v*sec-Z*(4.905*sec**2),(1-f/.36)**2)
                        n = len(verts)
                        verts.append(q)
                        offsets.append(Y*(discharge*(.16+.077*cos(lane+13*f)))*strain**.68)
                        tear = .41*sin(lane+3*f)+.29*cos(21*f-2*lane)+.19*sin(43*f+lane)
                        # Perforate the margins while retaining a wandering aerated core.
                        torn = min(1,max(0,(f-breakup)*1.36/discharge))
                        margin = 1.06-abs(side-1/cols-.18*torn*sin(phase+6*f))
                        margin -= torn*(.27+.37*tear)
                        split = sin(1.67*lane+4*f+.78*sin(13*f+phase))+.61*tear
                        reserve = 1.48-torn*(1.72-.46*discharge+.22*cos(19*f+phase))-split
                        reserve -= .53*f*f+.26*torn*sin(4*lane+17*f)
                        axis_offset = side-1/cols-.13*sin(phase+5*f)
                        core = abs(axis_offset)<(.32 if x<0 else .43)+.09*tear
                        if j and k and (core or (margin>0 and reserve>0)):
                            bubbles = cos(lane*2.4+5*f+tear)+.42*f
                            if core:
                                m = aerated if bubbles>-.57 else falls
                            else:
                                m = fringe if margin<.19 or reserve<.46 else falls
                            face((n-cols-2,n-cols-1,n,n-1),m,True)
                if end.z<SEA:
                    # Intersect the wind-displaced centerline with the sampled sea.
                    stride = cols+1
                    mid = start_vertex+cols//2
                    for row in range(rows-1,-1,-1):
                        a = verts[mid+row*stride]
                        b = verts[mid+(row+1)*stride]
                        above,below = clearance(a),clearance(b)
                        if above>=0>below:
                            hit_point = a.lerp(b,above/(above-below))
                            break
                    else:
                        hit_point = verts[mid+rows*stride].copy()
                        hit_point.z -= clearance(hit_point)
                    landings.append(hit_point)
                    sources.append((hit_point,.84+1.08*breadth,1.04+.52*power,True))
                close_sheet(first,offsets,fringe)
                # Spray fans peel away from the contact patch with upward momentum.
                for tooth in range(11):
                    base = origin+X*breadth*(tooth/5-1)
                    kick = Y*(2.3+1.3*cos(tooth))+X*2.1*sin(7*tooth+i)+Z*(2.3+1.74*sin(tooth*4+x))
                    tube([base+kick*t-Z*(4.905*t*t) for t in (0,.09,.21,.36,.52)],
                         [.054,.068,.038,.018,.004],aerated if tooth%3 else fringe,5)
                wind = V((.48,.82,0))
                # Short jets separate at the margins and disperse downwind.
                for sign in (-1,1):
                    for j in range(7):
                        start = duration*spray.uniform(.06,.81)
                        span = min(duration-start,spray.uniform(.09,.26))
                        base = origin+v*start-Z*(4.905*start**2)
                        base += X*(sign*breadth*(.71-.39*start/duration))
                        kick = v-Z*(9.81*start)+X*sign*spray.uniform(.68,2.51)+wind*spray.uniform(.32,1.87)
                        tube([base+kick*t-Z*(4.905*t*t) for t in (0,.32*span,.71*span,span)],
                             [.044,.032,.016,.004],fringe if start>.14 else aerated,5)
                # Detached ligaments inherit launch velocity, then stretch and atomize.
                for jet in range(5+cols//3):
                    offset = X*breadth*spray.uniform(-1,1)
                    dv = radial(jet*2.4)*spray.uniform(.13,1.12)
                    for j in range(15):
                        sec = duration*(j+spray.random())/15
                        speed = (v-Z*(9.81*sec)).length
                        q = origin+offset+(v+dv)*sec+(wind*.47-Z*4.905)*sec**2
                        tangent = v+dv-Z*(9.81*sec)
                        radius = spray.uniform(.024,.062)*(.54+.46*discharge)*(1-.42*sec/duration)/sqrt(speed)
                        if spray.random()>.19+.39*sec:
                            rod(q,q+tangent*(duration*.032*(1-.82*sec/duration)),radius,aerated if sec<.12 else fringe,4)
                        else:
                            drop = q+(dv*.47+wind*spray.uniform(.47,2.31))*sec**2
                            rod(drop,drop+tangent*.009,radius*.84,aerated,4)
                            if j>5 and jet%2==0:
                                for k in range(3):
                                    bead = drop+radial(k*2.4+j)*(.047+.038*k)-Z*(k*.083)
                                    rod(bead,bead+tangent*.006,radius*.63,fringe if k else aerated,4)
                phases.extend([phase]*(len(verts)-start_vertex))
        cascade = flush('Free fall')
        # Keep the ledge outside the animated surge mesh.
        state = rng.getstate()
        for strike in strikes:
            toe = strike-Z*.29
            loft([[toe+V((dx*scale,dy,z+.18*dx)) for dx,dy in
                   ((-1,-10),(1,-10),(.83,.16),(.12,.65),(-.72,.34))]
                  for scale,z in ((.64,-1.12),(1,.07),(.91,.32))],wet)
            flush('Lower splash ledge')
            oval(strike+Y*.62+X*.39,(1.84,1.49,.64),mist,10)
            flush('Lower ledge mist')
        rng.setstate(state)
        cascade.shape_key_add(name='Basis')
        # Quadrature keys advect a crest down the accelerating sheet in 41 frames.
        for wave,driver in ((sin,'cos'),(cos,'-sin')):
            ripple = cascade.shape_key_add(name='Descending surge '+driver)
            for point,offset in zip(ripple.data,phases):
                a,b,z = point.co
                t = sqrt(max(0,(.16-z)/14.65))
                phase = 24*t+.69*a+offset*min(1,max(0,(t*t-.254)*3))
                point.co += V((.16*wave(phase),.26*wave(phase+1.2),.11*wave(phase+.4)))*t*t
            ripple.slider_min = -1
            ripple.driver_add('value').driver.expression = f'{driver}(frame*24/41)'
        end = sum(landings,V((0,0,0)))/len(landings)
        boil = bank('Submerged aeration',1.12*power,(.54,.87,.81))
        for i,q in enumerate(landings):
            state = rng.getstate()
            reach_out = 1.63+power*(1.24+1.08*cos(i*4+x))
            oval(q+Y*(reach_out*.48)+X*.48-Z*.44,
                 (.53+.22*width,reach_out*.76,.61+.18*sin(i)),boil,12)
            if i:
                rng.setstate(state)
            flush('Submerged boil')
            height = (2.15+2.42*power)*(.84+.28*sin(i*4+x))
            span = 3.74+1.86*power+.75*cos(i*5)
            box(q+wind*(.24*height)+Z*(.34*height),(span,span*1.43,height),mist)
            plume = flush('Wind-sheared plunge spray')
            plume.driver_add('location',0).driver.expression = f'.19*sin(frame*.12+{x+i})'
        for j in range(0,72,4):
            bearing = j*2.4+spray.uniform(-.69,.69)+.78*terrain.noise(end+X*j)
            # Low splash crowns turn back into the plunge pool.
            for i in range(32):
                t = spray.random()
                velocity = spray.uniform(2.8,6.23)*(.72+.44*power)
                seconds = t*2*velocity/9.81
                direction = radial(bearing+spray.uniform(-.23,.23))
                drift_speed = direction*spray.uniform(1.4,5.6)+Y*1.32+X*.61
                drop = landings[(j//4)%len(landings)]+direction*.42+drift_speed*seconds
                drop += Z*(velocity*seconds-4.905*seconds**2)+wind*(1.36*seconds**2)
                rod(drop,drop+(drift_speed+Z*(velocity-9.81*seconds))*.014,
                    spray.uniform(.009,.031),aerated,4)
            for k in range(5):
                t = k/4
                for m in range(6):
                    q = landings[(j//4)%len(landings)]+radial(bearing+(m-2.5)*(.05+.09*t))*(.33+(2.21+1.03*sin(j))*t)
                    q.z += (.91+.52*cos(j)+.36*sin(4*m+j))*4*t*(1-t)*(.64+.19*width)-.32*(2*t-1)**4
                    n = len(verts)
                    verts.append(q)
                    if m and k and spray.random()>.08+.67*t*t:
                        face((n-7,n-1,n,n-6),aerated if k==1 else fringe,True)
        wash = flush('Plunge turbulence')
        wash.shape_key_add(name='Basis')
        surge = wash.shape_key_add(name='Rebounding foam')
        for point in surge.data:
            a,b,z = point.co
            point.co += V((.18*sin(b*3),.23*cos(a*2),.26*sin(a*3+b*4)))
        surge.slider_min = -1
        surge.driver_add('value').driver.expression = f'sin(frame*.37+{x})'
    # The moored hull displaces water at the wet strakes, with no propulsion wake.
    for side in (-1,1):
        for j in range(-14,15):
            t = j/16
            q = skiff_hull(t,(.36-.38*t*t)/(1.09+.14*t**3),side)
            sources.append((q+Y*side*.13,.54,.87+.26*cos(2*j+side),False))
    for sign in (-1,1):
        for j in range(3):
            sources.append((skiff_center+X*sign*4.59+Y*(1.36+.63*j),1.04,1.13,False))
    froth(sea,sources)


def bridge(a,b,sag,width,paint):
    u = (b-a).normalized()
    v = Z.cross(u).normalized()
    n = int((b-a).length/.29)
    def point(t):
        settlement = width*.116*sin(pi*t)*sin(9*t+.23*a.x)
        return a.lerp(b,t)-Z*settlement-Z*(4*sag*t*(1-t)*(1+.24*(2*t-1)+.065*sin(7*t+a.x)))+v*(.19*width*sin(pi*t)*(1+.33*cos(5*t)))
    for i in range(n):
        l,r = point(i/n),point((i+1)/n)
        axis = (r-l).normalized()
        cross = (v+Z*(.032*sin(i*3.83+a.x)+.058*sin(i*.41+a.x))).normalized()
        damp = (l.z+r.z)*.5<min(a.z,b.z)-.35 or (i%6==0 and sin(i+a.x)>.32)
        box((l+r)/2+Z*.021*sin(i*7)+v*.038*cos(i*3.2),
            ((r-l).length*(.93+.04*cos(i*5)),width+.114*cos(i*5),.122+.017*sin(i*3+a.x)),trim if damp else wood,axis,cross,axis.cross(cross))
    for side in (-1,1):
        path = [point(i/n)+side*v*(width*.47+.034*cos(i*2.4+side))+Z*.032*sin(i*.81+side) for i in range(n+1)]
        tube([p-Z*.17 for p in path],.252 if width>1.5 else .117,trim)
        if width>1.5:
            # Paired arch ribs carry the deck through short timber spandrels.
            rib = [p-Z*(.34+.76*(2*j/n-1)**2) for j,p in enumerate(path)]
            tube(rib,[.207+.092*(2*j/n-1)**2 for j in range(n+1)],trim,10)
            for j in range(0,n,4):
                rod(rib[j],path[min(n,j+3)]-Z*.16,.132,wood)
            for j in range(0,n,2):
                seat = path[j]-Z*.24
                box(seat,(.18,.43,.36),iron,u,v)
                rod(seat,seat+v*side*.25,.069,gold,8)
                if sin(.67*j+a.x+side)>.43:
                    bolt = seat+v*side*.22
                    tube([bolt,bolt-Z*.13,bolt-Z*.24],[.074,.049,.008],teal,6)
            for j in (0,n):
                foot = path[j]
                rod(foot-Z*1.26,foot+Z*.13,.42,paving,8)
                box(foot-Z*.47,(1.17,.97,.68),paving,u,v)
                tube([foot+v*side*.48+u*t-Z*(.19+.07*sin(t*7+j)) for t in (-.44,0,.38)],
                     [.018,.096,.012],moss,6)
        for h in (0,.54,.97):
            tube([p+Z*(h-((.074+.042*cos(j*.63+side))*sin(pi*(j%3)/3) if h==.54 and j<n else 0))
                  for j,p in enumerate(path)],
                 [((.043 if width>1.5 else .033) if h!=.54 else .022)*(1+.12*sin(p.x*3+p.y)) for p in path],paint)
        spacing = 6 if width>1.5 else 4
        for bay in range(0,n,spacing):
            i = bay+round(1.24*sin(bay*1.71+a.x+side*.61)) if bay else 0
            if n-i<2:
                break
            p = path[i].lerp(path[i+1],.43+.42*sin(i*7+side+a.x)) if i else path[0]
            lean = v*(.047*sin(2.7*p.x+side))+u*(.033*cos(p.y*3))
            rod(p-Z*.24,p+lean+Z*(1.012+.031*sin(p.x)),(.061 if width>1.5 else .047)+.011*cos(p.y*6+p.x),paint)
            rod(p-Z*.08,p+Z*.12,.079,iron)
            joint = p+lean*.6+Z*.54
            rod(joint-v*side*.04,joint+v*side*.079,.028,gold,6)
            rod(p-Z*.16,p-Z*.16-v*side*width*.94,.08,trim)
        rod(path[-1]-Z*.24,path[-1]+Z*1.02,.054,paint)


def deck(p,u,v,w=5,d=4):
    box(p-Z*.19,(w,d,.38),trim,u,v)
    # Bow the outer fascia between supports.
    for j in range(8):
        t = (j+.5)/8
        sag = .049*sin(pi*t)*sin(p.x+p.z)
        box(p-v*d*.5+u*(t-.5)*w-Z*(.09+sag),(w/8+.012,.15,.16),wood,u,v)
    # The lower galleries open toward the seaward crossings.
    entry = -1 if p.z<0 else 1
    for side in (-1,1):
        q = p+u*side*(w/2-.09)
        for t in range(9):
            if 5 <= t <= 7:
                continue
            b = q+v*entry*d*(t/8-.5+.024*sin(pi*t/4)*cos(p.x+t*4))
            rod(b,b+Z*.95,.041+.005*sin(t*3.4+p.z),trim)
        rod(q-v*entry*d/2+Z*.95,q+Z*.95,.036,wood)
        for edge in (-1,1):
            b = q+v*edge*d/2
            rod(b-Z*.15,p-Z*(1.7+.36*cos(p.x+edge))+v*edge*.5,.17,trim)
            for j in range(5):
                c = b-u*side*(.38*j+.049*sin(j*pi/4)*cos(j*4+p.x))
                rod(c,c+Z*.95,.04,trim)
            rod(b+Z*.95,b+Z*.95-u*side*1.52,.036,wood)


def cottage(p,a,s=1):
    v,u = -radial(a),radial(a+pi/2)
    age = sin(3.71*a+1.26*p.z)
    pitch_ratio = .69+.29*sin(a*4+s*3+p.z*.39)+.092*age
    ridge = 1.90+2.24*pitch_ratio
    deck(p,u,v,5*s,4.1*s)
    def at(x,y,h):
        return p+s*(u*x+v*y+Z*h)
    wall_start = len(verts)
    lamps = []
    clay = teal if a in (.057,2.17) else iron if a==4.06 else rng.choice(clays)
    box(at(0,0,.16),(3.37*s,2.74*s,.31*s),rock[2],u,v)
    for i in range(7):
        box(at((i-3)*.49,0,.17),(.463*s,2.82*s,rand(.34,.56)*s),rng.choice(rock),u,v)
    for x in (-1.6,1.6):
        box(at(x,-1.52,1.93),((.41+.063*cos(x+a))*s,.71*s,(.33+.052*sin(a+p.z))*s),trim,u,v)
        rod(at(x,-1.87,1.93),at(x,-1.96,1.93),.081*s,gold)
        tube([at(x,y,z) for y,z in ((-1.37,1.08),(-1.56,1.56),(-1.96,1.78),(-2.03,1.96))],
             [s*w for w in (.13,.19,.15,.08)],wood,9)
        tube([at(x,-1.48,1.29+.11*age),at(x*.81,-1.53,1.61+.09*age),
              at(x*(.53+.116*age),-1.48,2.03)],[.145*s,.116*s,.127*s],wood,8)
        oval(at(x,-1.54,1.52),(.06*s,)*3,gold)
    for x in (-.82,.82):
        box(at(x,-1.64,.49),(1.33*s,.53*s,.39*s),wood,u,v)
        box(at(x,-1.94,.61),(1.46*s,.15*s,.12*s),gold,u,v)
        box(at(x,-1.93,.33),(1.43*s,.16*s,.09*s),trim,u,v)
        for j in range(3):
            path = [at(x+.34*(j-1)+.07*sin(k+j),-2.04-.09*sin(k*.6),.7-k*(.103+.03*j))
                    for k in range(7)]
            tube(path,.027*s,leaves[0],5)
            for k,q in enumerate(path[1:]):
                oval(q+u*.066*s*(-1)**k,(.042*s,.031*s,.046*s),flowers[(j+1)%4] if k%3==2 else leaves[2],5)
        for i in range(10):
            q = at(x+rand(-.57,.57),-1.83,rand(.69,1.03))
            oval(q,(.094*s,.071*s,.052*s),leaves[1],5)
            bloom = rng.choice(flowers)
            oval(q+Z*.06*s,(.057*s,.068*s,.037*s),leaves[2],5)
            for j in range(3):
                head = q+s*(u*.067*cos(i+2.4*j)-v*.053+Z*(.148+.046*sin(3*i+j)))
                rod(q,head,.003,leaves[0],4)
                for k in range(5):
                    angle = k*tau/5+i
                    axis = u*cos(angle)+Z*sin(angle)
                    across = Z*cos(angle)-u*sin(angle)
                    tip = head+axis*(.035+.009*cos(i+j))-v*.012
                    n = len(verts)
                    verts.extend((head,tip-axis*.014-across*.016,tip,tip-axis*.014+across*.016))
                    face((n,n+1,n+2,n+3),bloom)
    if rng.random()<.56:
        box(at(1.23,.74,3.04),(.46*s,.51*s,1.38*s),rock[0],u,v)
        box(at(1.23,.74,3.7),(.59*s,.61*s,.18*s),clay,u,v)
    box(at(0,0,1.05),(2.36*s,.96*s,2.1*s),trim,u,v)
    for side in (-1,1):
        loft([[at(x,side*y,z) for x,z in [(-1.73,2.08),(1.73,2.08),(0,ridge-.15)]]
              for y in (1.31,1.34)],plaster)
        for y in (-.91,.91):
            box(at(1.65*side,y,1.14),(.18*s,.67*s,1.97*s),plaster,u,v)
        for x in (-1.44,1.44):
            rod(at(x,side*1.39,2.04),at(0,side*1.39,ridge-.24),.084*s,trim)
        rod(at(0,side*1.4,2.04),at(0,side*1.4,ridge-.2),.091*s,wood)
        for z,height in ((.32,.64),(1.95,.3)):
            box(at(0,side*1.23,z),(3.45*s,.2*s,height*s),plaster,u,v)
        # Soot and damp beneath the projecting fascia.
        box(at(0,side*1.339,2.014),(3.42*s,.027*s,.128*s),trim,u,v)
        # Discolored limewash directly below the low ends of the fascia.
        for j in range(7):
            x = (j-3)*.47+.13*sin(j*3+a)
            depth = (.22+.14*age)*max(0,cos(2*x+a+side))
            if depth>.037:
                tube([at(x,side*1.333,1.96-t*depth) for t in (0,.42,1)],
                     [.036*s,.021*s,.002*s],trim,5)
        for x in (-1.67,.12*age,1.67):
            box(at(x,side*1.34,1.05),((.197+.029*sin(4*x+a))*s,.246*s,2.14*s),trim,u,v)
        for x in (-.82,.82):
            # Recess the lit wall behind a deep, timber-lined reveal.
            for edge in (-1,1):
                box(at(x+edge*.56,side*.83,1.2),(.07*s,.72*s,1.2*s),trim,u,v)
            for height in (.63,1.79):
                box(at(x,side*.83,height),(1.12*s,.72*s,.06*s),wood,u,v)
            room = panes[int(37*abs(sin(9*a+4.2*x+1.7*side+p.z)))%4]
            if side<0 and sin(3*a+p.z+2*x)>.84:
                room = panes[2]
            elif cos(a*3+p.z+side*.8)>.32 or (room==panes[2] and side>0):
                room = panes[0]
            if side<0 and x*age>.36:
                # Partly closed plank shutter on the weather side.
                sign = 1 if x>0 else -1
                for j in range(3+int(2*abs(age))):
                    box(at(x+sign*(.46-.14*j),-1.52,1.21),(.134*s,.064*s,1.08*s),wood,u,v)
                for h in (.86,1.57):
                    box(at(x+sign*.31,-1.568,h),(.46*s,.04*s,.064*s),iron,u,v)
            box(at(x,side*(.58+.056*sin(7*x+a+p.z)),1.2),(1.12*s,.025*s,1.16*s),room,u,v)
            if room==panes[2]:
                # A low lamp inside the reveal catches on the sill and muntins.
                rod(at(x+.29,side*.77,.69),at(x+.29,side*.77,.92),.084*s,light,8)
                lamp = bpy.data.lights.new('Sill lamp','POINT')
                lamp.energy = 8*s*s
                lamp.color = (1,.46,.18)
                lamp.shadow_soft_size = .085*s
                lamp.volume_factor = 0
                lamps.append(place('Sill lamp',lamp,at(x+.16,side*.76,.87)))
            box(at(x,side*(1.119+.028*sin(a+x)),1.2),(1.12*s,.006*s,1.16*s),glass,u,v)
            for dx in (-.26+.06*age,.22+.041*side):
                rod(at(x+dx,side*1.22,.64),at(x+dx,side*1.22,1.8),.023*s,iron)
                for h in (1.02,1.55):
                    tube([at(x+dx+.21*cos(k*pi/2),side*1.204,h+.23*sin(k*pi/2))
                          for k in range(5)],.031*s,iron,6)
            for dx in (-.61,.61):
                box(at(x+dx,side*1.32,1.2),(.113*s,.48*s,1.26*s),wood,u,v)
                box(at(x+dx*.79,side*1.27,1.2),(.083*s,.27*s,1.15*s),trim,u,v)
            box(at(x,side*1.49,.62),(1.47*s,.46*s,.17*s),wood,u,v)
            box(at(x,side*1.28,1.2),(.095*s,.32*s,1.2*s),trim,u,v)
            for h in (.59,1.36,1.81):
                box(at(x,side*1.405,h),(1.24*s,.26*s,.071*s),trim,u,v)
        lining = rng.choice(panes)
        if sin(a+p.z)<=.09:
            lining = panes[0]
        if side<0:
            for y in (-.63,.63):
                box(at(1.82*side,y,1.19),(.27*s,.14*s,1.34*s),trim,u,v)
            for z in (.63,1.81):
                box(at(1.84*side,0,z),(.36*s,1.48*s,.14*s),wood,u,v)
            box(at(1.23*side,0,1.22),(.025*s,1.12*s,1.05*s),lining,u,v)
            box(at(1.69*side,0,1.22),(.006*s,1.12*s,1.05*s),glass,u,v)
        for z in (.15,1.98):
            box(at(0,0,z),(3.58*s,2.84*s,.16*s),trim,u,v)
        slope = (u-Z*pitch_ratio*side).normalized()
        normal = slope.cross(v)
        beam = (v+Z*(.041*age*side)).normalized()
        box(at(side*1.92,0,1.92),(.23*s,4.12*s,(.19+.057*age)*s),trim,u,beam,u.cross(beam))
        for k in range(8):
            x = (k+.5)*.27
            for j in range(12):
                b = at(side*(x+.024*sin(7*j+k+a)),(j-5.5+.5*(k%2)+.051*sin(j+4*k+a))*.305,ridge-x*pitch_ratio+rand(-.044,.044))
                m = clay if rng.random()<.86 else rng.choice(clays)
                weather = sin(1.31*j+.78*k+side*4+a+.85*sin(4*j+7*k))
                if clay in clays and abs(weather)>.67:
                    m = clays[1 if weather<0 else 2]
                runoff = cos(.91*(j+.5*(k%2))+a+side+.14*sin(k*1.4))
                if k>=3 and runoff>.94-.063*k-.24*age:
                    m = clays[1] if clay in clays else iron
                elif cos(.71*j+p.z+side)+sin(.93*k+a)>1.51+.29*age:
                    m = tile if clay in clays else teal
                    b += normal*.078*s+slope*(.096*s*side)
                b += v*s*.024*cos(12.41*j+5.67*k+a)
                b += slope*s*side*(.073*sin(2.31*j+3.7*k+p.z)-.129*max(0,-weather)**5*(k==7))
                b -= Z*s*(.063+.011*k)*max(0,sin(j*.66+a+side)+.23*cos(k*.83))
                pitch = (slope+normal*(.24+.13*weather+.052*age+.063*sin(j*5.1+k))*side).normalized()
                box(b,((.529+.064*weather+.042*age-.158*max(0,-weather)**8)*s,(.338+.021*cos(j*3+k+a))*s,(.058+.014*weather)*s),m,pitch,v,pitch.cross(v))
                lip = b+pitch*side*(.237-.069*max(0,-weather)**6)*s+pitch.cross(v)*.053*s
                if (k>=4 and runoff>.74-.21*age) or (weather<-.81 and runoff>.16):
                    tube([lip+v*s*y for y in (-.16,-.037,.14)],[.019*s,.078*s,.012*s],moss,5)
                rod(lip-v*(.13+.051*weather)*s,lip+v*(.071 if weather<-.84 else .146)*s,.014*s,clay_edge if m in clays and weather>.38 else m,5)
                rod(b+normal*.047*s-pitch*.19*s,b+normal*.047*s+pitch*.19*s,.034*s,m,6)
            oval(at(side*x,-1.86,ridge-.13-x*pitch_ratio),(.09*s,)*3,wood,6)
        for y in (-1.84,1.84):
            tube([at(side*t,y,ridge-.17-pitch_ratio*t+.11*sin(t*3)) for t in (0,.52,1,1.51,1.96,2.24)],
                 [w*s for w in (.096,.117,.098,.124,.106,.079)],wood)
            for j in range(5):
                x = .23+.42*j
                q = at(side*x,y*1.147,ridge-.32-pitch_ratio*x+.11*sin(x*3))
                tube([q+u*side*s*.14*k-Z*s*.12*(1-k*k) for k in (-1,-.5,0,.5,1)],.064*s,clay_edge,6)
            rod(at(side*1.89,y,2.02),at(side*2.29,y,1.99),.069*s,gold)
            rod(at(0,y,ridge),at(side*2.36,y,1.9),.103*s,trim)
        oval(at(1.96*side,-1.6,1.67),(.14*s,.14*s,.24*s),glass)
    rod(at(0,-1.93,ridge+.06),at(0,1.93,ridge+.06),.118*s,clay)
    # Keep the eaves at human height while preserving each roof's rise.
    for q in verts[wall_start:]+[lamp.location for lamp in lamps]:
        q += v*((q-p).dot(v)*.198*cos(2*a+p.z))
        q += u*((q-p).dot(u)*.123*age)
        height = (q.z-p.z)/s
        q.z += min(2,height)*(1.055-s)
        if height>2:
            # Settle the rafters, ridge and gable infill together.
            rise = (height-2)/(ridge-2)
            q += u*((.41*age+.33*sin(p.x))*s*rise)
            q.z -= .135*rise*max(0,1-((q-p).dot(v)/(.19+1.86*s))**2)
    # Fit the 90 cm entry in metres after adjusting eave height.
    jamb = at(1.81*(1+.123*age),0,0)
    for sign in (-1,1):
        box(jamb+v*.51*sign+Z*1.05,(.18,.12,2.1),trim,u,v)
    for j in range(6):
        box(jamb+v*(j-2.5)*.15+Z*1.05,(.072,.146,2.1),wood,u,v)
    for j in range(-2,3):
        box(jamb+v*j*.19+u*.12-Z*(.024 if abs(j)<2 else 0),
            (.39,.188,.105),wood,u,v)
    for h in (.31,1.62):
        for sign in (-1,1):
            rod(jamb+u*.08+v*.36*sign+Z*h,jamb+u*.102+v*.36*sign+Z*h,.026,gold,6)
        box(jamb+u*.065+Z*h,(.044,.86,.081),iron,u,v)
    rod(jamb+u*.05+v*.32+Z,jamb+u*.15+v*.32+Z,.042,gold)


def pagoda_roof(p,w,d,h,mat):
    bays = round(w/.31)
    for side in (-1,1):
        def edge(i):
            t = (i+.14*sin(i*3.76+p.z)*(1-(i/bays)**2))/bays
            sag = .245*(1-t*t)*(.61+.39*cos(6*t+p.z+side))
            return [p-Z*sag+X*w*t+Y*side*(d+.045*sin(i*3+p.z))+Z*(h*abs(t)**4*.43+.028*cos(i*5+side)),
                    p-Z*sag*.79+X*w*t*.83+Y*side*d*.49+Z*h*(.28+.18*t**4),
                    p-Z*sag*.51+X*w*t*.69+Z*h*(1+.15*t**4)]
        for i in range(-bays,bays):
            a,b = edge(i),edge(i+1)
            for j in (0,1):
                k = len(verts)
                verts.extend([a[j],b[j],b[j+1],a[j+1]])
                ids = (k,k+1,k+2,k+3)
                face(ids if side<0 else ids[::-1],mat)
            # Water follows low eaves and broken joints into the courses below.
            drain = a[0].z<p.z-.087 and terrain.noise(a[0]*.86)>.015
            rib = [q+Z*.042 for q in a]
            chip = max(0,sin(11*i+p.z+side+.93*cos(i*.71+p.z)))**6
            rib[0] = rib[0].lerp(rib[1],.22*chip)
            tube(rib,[.059-.032*chip,.061,.056],gold if drain else mat)
            if drain:
                # Verdigris washes from the flashing across the fascia at low points.
                lip = a[0]+Y*side*.125
                tube([lip,lip-Z*.18,lip-Z*.31,lip-Z*(.49+.16*sin(i))],
                     [.041,.062,.029,.005],teal,5)
                tube([q+Z*.128 for q in (a[0],a[0].lerp(b[0],.52),b[0])],[.021,.102,.017],moss,6)
            for j in (0,1):
                courses = max(1,round((a[j+1]-a[j]).length/.31))
                for course in range(courses):
                    weather = .54*sin(i*4.74+course*2.1+j*1.23+p.z+side)+.86*terrain.noise(a[j]*2+Z*course)
                    t = (course+.33+.21*(i%2)+.23*weather+.12*sin(i*course+side))/courses
                    q = a[j].lerp(a[j+1],t)
                    far = b[j].lerp(b[j+1],t)
                    slope = (a[j+1]-a[j]).normalized()
                    along = (far-q).normalized()
                    normal = along.cross(slope).normalized()*(-side)
                    length = (a[j+1]-a[j]).length/courses
                    settlement = (.083*max(0,cos(i*.49+side+p.z))+.049*drain+.056*weather)*(1-j*.64)
                    skew = .043*sin(i*12.73+course*3.4+side+p.z+.73*weather)
                    if weather>.86 and not drain:
                        # A loose nail lets one corner lift and slide downslope.
                        q += normal*.046-slope*.072
                        far -= slope*.052
                    q -= Z*(settlement+skew)
                    far -= Z*(settlement-skew)
                    lap = (slope-normal*(.22+.132*weather)+along*skew).normalized()
                    repair = sin(.67*i+side+p.z+.42*sin(course*1.41))+.38*cos(.86*course+j*3)
                    finish = iron if repair>.61 or (j==course==0 and weather<.41) else mat
                    if drain and j==0:
                        finish = gold if course==0 or weather>.81 else iron
                    box((q+far)*.5+normal*(.078+.043*weather)+along*skew*.46+lap*.052*sin(3*i+course+p.z),
                        ((far-q).length*.99,length*(1.42+.25*weather+.13*sin(p.z+side+i*3.7+course)-.89*chip*(course==j==0)),.039+.009*weather),finish,along,lap*(-side),along.cross(lap)*(-side))
                    if drain and j==0 and weather<.48 and course<courses*.74:
                        seam = q+normal*.112-lap*(.38*length)
                        tube([seam,seam.lerp(far+normal*.11,.41),far+normal*.09],
                             [.017,.056-.023*weather,.008],moss,5)
                    if weather>.88:
                        bolt = (q+far)*.5+normal*.11
                        rod(bolt,bolt+normal*.031,.032,gold,6)
                    if weather>-.61 and not (course==j==0 and chip>.48):
                        rod(q+Z*.026,far+Z*.026,.016,finish,7)
            if i%2==0:
                rod(a[0]-Y*side*.25,a[0]+Y*side*.16,.079,trim)
                rod(a[0]+Y*side*.16,a[0]+Y*side*.21,.058,gold)
        lip = [edge(i)[0]-Z*(.069*sin(.57*i+side+p.z)+.025*cos(4*i)) for i in range(-bays,bays+1)]
        tube([b-Z*.39-Y*side*.24 for b in lip],.132,trim)
        tube([b-Z*.18 for b in lip],.093,red)
        tube([b-Z*.33+Y*side*.12 for b in lip],.042,teal)
        tube([b-Z*.465+Y*side*.05 for b in lip],.064,teal)
        for i,(a,b) in enumerate(zip(lip,lip[1:])):
            loss = max(0,sin(i*5.79+p.z+side))**8
            tube([a,a.lerp(b,.56)-Z*.068*loss,a.lerp(b,1-.32*loss)],
                 [.041,.043-.021*loss,.038],teal if loss>.12 else gilt,6)
        for b in lip[::3]:
            tube([b-Z*.2,b-Z*.51-Y*side*.18,b-Z*.77-Y*side*.52,b-Z*.84-Y*side*.94],
                 [.13,.16,.12,.093],red,9)
            box(b-Z*.69-Y*side*.17,(.52,.44,.105),teal)
            rod(b-Z*.54+Y*side*.19,b-Z*.54+Y*side*.26,.078,gilt,8)
            q = b-Z*.41+Y*side*.28
            box(b-Z*.54-Y*side*.1,(.34,.59,.28),red)
            for sign in (-1,1):
                tube([q-Z*.19,q+X*sign*.19,q+X*sign*.29-Z*.06,q+X*sign*.23-Z*.13],
                     [.115,.102,.078,.033],gilt,8)
        for i in (-bays,bays):
            a,b,c = edge(i)
            k = len(verts)
            verts.extend([a,b,c,p+X*(i/bays)*w*.87+Z*h*.24])
            face((k,k+1,k+2,k+3),mat)
            tube(edge(i),.136,gilt)
            q = edge(i)[0]
            tube([q,q+X*i*.013+Z*.13,q+X*i*.02+Z*.56],[.14,.1,.01],gold)
    tube([edge(i)[2] for i in range(-bays,bays+1)],.145,gold)


def square():
    group('03 • Hall of the Great Hero and cedar causeway')
    state = rng.getstate()
    damp = material('Rain-darkened paving',(.235,.196,.149),.39,(5,.035))
    for i in range(-12,13):
        for j in range(-7,8):
            # Shared edges keep irregular flagstones fitted along each course.
            left = i*.76+.143*sin(2.37*i+j)
            right = (i+1)*.76+.143*sin(2.37*(i+1)+j)
            x,y = (left+right)/2-.38+(j%2)*.38+.19*sin(1.5*j),j*.61-6
            edge = (x/9.2)**2+((y+6)/4.6)**2+.56*terrain.noise(V((x*.55,y*.49,1)))
            if .77<edge<1.21 and abs(x)>1.8:
                oval(V((x,y,-.031)),(.58,.42,rand(.06,.123)),soil,7,.21)
            if edge<1+.13*sin(i*3+j)+.089*cos(j*4) and (edge<.65 or cos(i*1.7+j*3)<.83):
                angle = (.087+.092*edge)*sin(i*5+j*3)
                settle = .033*terrain.noise(V((x*.64,y*.64,.1)))+.016*cos(i+j*6)
                # Repeated foot traffic beds the path down between the bridge and door.
                traffic = max(0,1-abs(y+4.2-.29*x+.28*sin(x))/1.14) if x<1 else 0
                center = V((x+.09*sin(j*4),y+.17*sin(x*.65)+.054*sin(1.73*j+.72*x),.049+settle-.026*traffic))
                along = (radial(angle)+Z*.052*sin(i+4*j)).normalized()
                across = radial(angle+pi/2)
                drip = abs(y+8.12+.12*sin(x*3))<.38 and -9<x<-2.8
                finish = damp if settle<(-.018 if not drip else .012) else rock[3] if -2<x<-.7 and -9<y<-8 else paving
                box(center,(right-left-.073,.539+.035*sin(i*4-j),.11+.024*cos(i*3+j)),
                    finish,along,across,along.cross(across))
                if drip or (traffic<.37 and abs(x)>2.3 and terrain.noise(center*.83)>.26-.46*max(0,edge-.47)):
                    joint = center+across*.29+Z*.044
                    tube([joint-along*.26,joint,joint+along*.24],[.007,.047,.009],moss,5)
                    for k in range(3):
                        oval(joint+along*rand(-.24,.24)+Z*.021,(rand(.024,.081),.046,.028),rock[k],5,.31)
                    for k in range(4):
                        base = joint+along*(k-2)*.069
                        tube([base,base+Z*.083,base+radial(k*2+i)*.11+Z*(.16+.09*cos(k+j))],
                             [.012,.023,.002],grass,4)
    rng.setstate(state)
    # Dark mortar sits below the chipped paver shoulders.
    oval(V((0,-6,-.09)),(9.18,4.57,.126),rock[2],48)
    p = V((-6,-4.7,.1))
    box(p-Z*.21,(7.87,5.96,.45),rock[2])
    flush('Plaza paving')
    for i in range(4):
        # Stagger stone joints over a recessed mortar core.
        w,d = 8-i*.68,6.12-i*.64
        seat = p+Z*(.083+.166*i)
        box(seat,(w-.19,d-.19,.117),rock[2])
        count = 8-i%2
        for j in range(count):
            box(seat+X*w*((j+.5)/count-.5),(w/count-.026,d-.042*(1+sin(3*j+i)),.166+.006*cos(4*j+i)),damp if i<2 and sin(j*2+i)>.31 else paving)
    box(p+Z*1.99,(5,2.08,2.8),trim)
    for side in (-1,1):
        for i in range(-5,6):
            box(p+X*i*.43+Y*side*1.09+Z*1.92,(.32,.08,1.97),panes[2 if -3<=i*side<=-2 else 3 if i*side==-1 else 1 if i>2 else 0])
            box(p+X*i*.43+Y*side*1.41+Z*1.92,(.32,.006,1.97),glass)
            box(p+X*i*.43+Y*side*1.56+Z*1.92,(.044,.117,1.97),trim)
        for i in (-3,-1,1,3):
            q = p+X*i+Y*side*1.92
            rod(q+Z*.55,q+Z*3.5,.213,red,16)
            rod(q+Z*.54,q+Z*(.86+.09*sin(i+side)),.231,trim,12)
            if cos(2*i+side)>.08:
                foot = q+Y*side*.21+Z*.68
                tube([foot-X*.24,foot,foot+X*.19+Z*.03],[.022,.096,.013],moss,6)
            rod(q+Z*2.86,q+Z*3.05,.224,trim,12)
            for j in range(3):
                box(q+Z*(2.94+j*.165),(.54+j*.37,.48+j*.25,.14),gold if j==1 else red)
            for sign in (-1,1):
                tip = q+X*sign*.82+Y*side*.42+Z*3.25
                tube([q+Z*2.56,q+X*sign*.37+Z*2.84,tip-Z*.23,tip],
                     [.135,.11,.16,.085],red,8)
                oval(tip-Z*.14,(.12,.14,.12),gold)
                tube([tip-Z*.14,tip-X*sign*.19-Z*.38,tip-X*sign*.39-Z*.34,
                      tip-X*sign*.43-Z*.22,tip-X*sign*.33-Z*.19],[.081,.091,.072,.055,.026],gilt,8)
            for h in (.7,3,3.28):
                rod(q+Z*h,q+Z*(h+.15),.225,gold)
        for h in (.86,2.95):
            box(p+Y*side*1.73+Z*h,(6.42,.11,.093),gold)
        for h in (1.02,1.47,2.31,2.61,2.84,3.29):
            box(p+Y*side*1.62+Z*h,(6.3,.128,.081),trim)
        oval(p+X*side*2.55-Y*2.18+Z*2.54,(.29,.29,.45),red)
    pagoda_roof(p+Z*3.44,4.89,3.42,1.64,teal)
    box(p+Z*4.57,(4.8,1.96,1.42),red)
    pagoda_roof(p+Z*5.18,4.16,2.46,1.96,iron)
    for i in range(-5,6):
        box(p+X*i*.39-Y*1.02+Z*4.99,(.26,.1,.47),gold)
    sign = p-Y*2.63+Z*2.65
    box(sign,(3.74,.18,1.04),iron)
    for side in (-1,1):
        box(sign+Z*side*.49-Y*.1,(3.82,.09,.078),gold)
        box(sign+X*side*1.83-Y*.1,(.08,.09,1.06),gold)
    hall = flush('大雄宝殿 • gilded double eaves')
    hall.scale = (1.04,)*3
    hall.location = -.04*p-X*1.23
    plaque = bpy.data.curves.new('大雄宝殿','FONT')
    plaque.font = bpy.data.fonts.load('/System/Library/Fonts/STHeiti Medium.ttc')
    plaque.body = '大雄宝殿'
    plaque.align_x = plaque.align_y = 'CENTER'
    plaque.size,plaque.extrude = .86,.026
    plaque.materials.append(gold)
    lettering = place('Hall inscription',plaque,hall.location+sign*1.04-Y*.115)
    # Bake the four glyphs so the saved scene needs no external font.
    graph = bpy.context.evaluated_depsgraph_get()
    glyphs = bpy.data.meshes.new_from_object(lettering.evaluated_get(graph))
    inscription = place('大雄宝殿',glyphs,lettering.location)
    inscription.rotation_euler.x = pi/2
    bpy.data.objects.remove(lettering,do_unlink=True)
    bpy.data.curves.remove(plaque)
    p = V((-27,-4,1))
    for side in (-1,1):
        q = p+X*side*1.67
        box(q-Z*.21,(1.41,1.48,.62),paving,radial(side*.14),radial(side*.14+pi/2))
        box(q+Z*.19,(1.08,1.21,.52),paving)
        tube([q+X*t-Y*.59+Z*(.096+.044*sin(9*t+side)) for t in (-.48,-.22,.14,.39)],
             [.012,.083,.061,.008],moss,6)
        box(q+Z*.53,(.83,.89,.23),rock[1])
        rod(q,q+Z*4.84,.29,red,16)
        for sign in (-1,1):
            knee = q+X*sign*.81+Z*4.21
            rod(q+Z*3.21,knee,.137,wood)
            rod(knee-Y*.23,knee+Y*.23,.064,gold,8)
        rod(q,q+Z*.8,.32,iron)
        oval(q+Z*3.09-X*side*.54,(.25,.25,.4),glass)
    box(p+Z*3.68,(5.36,.35,.28),red)
    box(p+Z*4.36,(5.98,.54,.37),red)
    pagoda_roof(p+Z*4.55,3.36,1,.63,teal)
    flush('Sky-Gate')
    bridge(p+X*3.9+Z*.1,V((-12.3,-4,.1)),-1.18,2,red)
    flush('Vermilion arch')
    p = V((5.15,-6.65,.1))
    for j in range(16):
        oval(p+radial(j*tau/16)+Z*.18,(.26,.25,.22),rock[j%4],7,.12)
    for i in range(9):
        d = radial(i*tau/9)
        rod(p+d*.81+Z*.11,p-d*.26+Z*.55,.114,trim)
        tube([p+d*.38+Z*.2,p+d*.24+Z*.6,p+d*.28+Z*rand(.76,1.58)],
             [.2,.15,.005],light if i%2 else glass)
    lamp = bpy.data.lights.new('Bonfire','POINT')
    lamp.energy,lamp.color,lamp.shadow_soft_size = 41,(1,.27,.045),.65
    place('Firelight',lamp,p+Z*.94)
    seat = V((7.88,-9.14,1.32))
    bough = seat+Z*4.25
    tube([Z*3.32,V((4.6,-2.9,5.35)),bough-X,bough+X*1.2],[.52,.38,.21,.095],oak,12,.16)
    flush('Story circle')
    pivot = bough
    seat = -Z*4.25
    for side in (-1,1):
        rod(seat+X*side*.79,X*side*.79,.059,cream)
    box(seat,(1.98,.68,.21),red)
    box(seat+Z*.125,(2,.71,.065),cream)
    swing = flush('Rope swing')
    swing.location = pivot
    swing.driver_add('rotation_euler',0).driver.expression = '.27*sin((frame-12)*.064)'
    swing.driver_add('rotation_euler',1).driver.expression = '.032*sin((frame-19)*.064)'


def mill():
    p = V((11.6,-3.65,0))
    rod(p-Z*.64,p+Z*.07,1.92,rock[2],13)
    for course in range(3):
        radius = 1.84-.05*course
        for j in range(16):
            d = radial((j+.5*(course%2))*tau/16)
            settle = .023*sin(j*4.1+course)
            box(p+d*(radius+settle)+Z*(.18+.36*course+.014*cos(j*2+course)),(.38*radius,.31,.34),paving,d.cross(Z),d)
    tube([p,p+Z*1.1,p+Z*6.2],[1.82,1.68,1.14],plaster,36,.014)
    for h,r in ((.22,1.84),(3.38,1.58),(6.19,1.36)):
        loop(p+Z*h,r,.14,wood)
    tube([p+Z*6.21,p+Z*8.26],[1.66,.07],tile,24)
    for i in range(9):
        d = radial(i*tau/9)
        u = d.cross(Z)
        post = radial((i+.5)*tau/9)
        tube([p+post*1.69+Z*1.06,p+post*1.51+u*.077*sin(i*4)+Z*3.38,
              p+post*1.18+Z*6.17],[.149,.132,.119],trim,9)
        rod(p+d*1.45+Z*3.41,p+post*1.26+Z*5.78,.078,wood)
        box(p+d*1.61+Z*2.2,(.61,.16,1.16),trim,u,d)
        box(p+d*1.699+Z*2.2,(.45,.014,.97),panes[(0,2,1,1,0,3,0,2,3)[i]],u,d)
        box(p+d*1.749+Z*2.2,(.45,.005,.97),glass,u,d)
        box(p+d*1.78+Z*2.79,(.77,.42,.047),gold,u,d)
        for sign in (-1,1):
            drip = p+d*1.98+u*sign*.32+Z*2.78
            rod(drip,drip-Z*(.051+.043*sin(7*i+sign)),.024,teal,5)
        box(p+d*1.76+Z*1.65,(.86,.47,.15),paving,u,d)
        for sign in (-1,1):
            rod(p+d*1.73-u*.21+Z*(2.2-.41*sign),p+d*1.73+u*.21+Z*(2.2+.41*sign),.034,iron,6)
        for h in (1.66,2.23,2.74):
            box(p+d*1.67+Z*h,(.71,.2,.1),trim,u,d)
        for side in (-1,1):
            box(p+d*1.73+u*side*.27+Z*2.2,(.11,.29,1.15),wood,u,d)
    q = p+Z*5.84-Y*1.94
    rod(q+Y*2,q-Y*.33,.28,wood)
    flush('Flour mill').scale.z = 1.13
    hub = q+Z*(5.84*.13)
    q = V((0,0,0))
    oval(q,(.4,.4,.4),gold)
    linen = material("Backlit linen",(.396,.342,.266),rough=.82,texture=(32,.005),leaf=True)
    thread = material('Flax stitching',(.27,.094,.028))
    for i in range(4):
        a = i*pi/2+.52
        d,t = X*cos(a)+Z*sin(a),Z*cos(a)-X*sin(a)
        tube([q,q+d*2.2,q+d*4.54],[.082,.064,.043],wood)
        def cloth(j,f):
            belly = sin(pi*f)*(.34*sin(pi*j/9)+.32*sin(pi*j/3)**2)
            belly *= (.72+.41*cos(2.23*i)+.16*sin(j*1.42+i))*(1+.32*cos(pi*f)+.21*sin(i*4+j*.71))
            # Straight battens at each lashing, billow only in the free spans.
            belly *= sin(pi*j/3)**2*(.62+.29*f)
            belly -= .047*sin(pi*j/3)**2*max(0,1-18*abs(f-.5))
            # A loose outer tie lets the leech twist while the spar stays taut.
            tension = (.96,.78,.64,1.04)[i]+.24*j/9
            slack = sin(pi*j/3)**2
            belly *= .81/tension
            belly += slack*f**2*(1-tension)*(.31+.18*sin(3*j+i))
            belly += slack*f*(.14+.086*cos(i*2+j*.46))
            # Radial tension folds converge at each tied eye.
            belly += .052*f**3*sin(pi*j/3)*sin(11*j+19*(1-f)+i)
            belly += slack*f*(.052*sin(25*f+2*j+i)+.026*sin(7*j-11*f))
            belly += slack*f**2*(.092*sin(j*2+i)+.048*cos(4*j-6*f))
            fray = slack*(.19*sin(23*j+i)-.51*max(0,cos(5*j+i))**8)*f**5
            fray -= slack*f**7*(.21+.32*(i==2))*max(0,1-abs(j-4.6-.76*i)*1.52)
            return d*(1.17+j*.37)+t*((.64+j*.076)*f+fray)-Y*belly-Z*(.118+.043*cos(i))*slack*f**1.5
        tear = (27,35,38,11)[i]
        loss = (0,4,7,5)[i]
        def torn(row,k):
            return k>16-loss and abs(row-tear)<=.62*(k-16+loss)+.56*sin(4*k+i)
        for j in (0,3,6,9):
            rod(cloth(j,0)+Y*.04,cloth(j,1)+Y*.04,.026,wood)
            tube([cloth(j,k/5)-Y*.022 for k in range(6)],.036,thread,5)
            eye = cloth(j,1)
            rod(eye-Y*.058,eye+Y*.074,.047,gold,7)
            tube([eye,eye+t*.081+Y*.02,eye+Y*.097],[.021,.017,.013],thread,5)
        for j in range(55):
            for k in range(17):
                verts.append(cloth(j/6,k/16))
                if j and k:
                    n = len(verts)
                    if not torn(j,k):
                        face((n-19,n-2,n-1,n-18),linen,True)
        for k in range(77):
            b = cloth((k+.33*sin(17*k+i))*9/77,1)
            if sin(.41*k+i)<-.33 or abs(k*54/77-tear)<.62*loss:
                continue
            pull = (.074+.048*sin(k*3+i)+.32*max(0,cos(.37*k+i))**6)*(.62+sin(pi*k*3/77)**2)
            tube([b,b+t*pull*.53-Y*.041,b+t*pull-Y*.083-Z*(.06+pull*.39)],[.011,.007,.001],linen,4)
        for j in range(24):
            a = j*9/24
            for f in (.06,.5,.95):
                rod(cloth(a,f)-Y*.021,cloth(a+.19,f+.014)-Y*.021,.014,thread,5)
        tube([cloth(k*.5,.06)-Y*.035 for k in range(19)],.014,thread,5)
        tube([cloth(8.38,k/10)-Y*.035 for k in range(11)],.046,red,6)
        # Broken hem exposes individual warp threads at the tear.
        gap = int(.62*loss)
        for start,stop in ([(0,54)] if i==0 else [(0,tear-gap-1),(tear+gap,54)]):
            for f in (.95,1):
                tube([cloth(j/6,f)-Y*.035*(f<1) for j in range(start,stop+1)],.014,thread,5)
        if i:
            for k in range(11):
                row = tear+round(gap*(k/5-1))
                edge = next((m-1 for m in range(17-loss,17) if torn(row,m)),16)
                b = cloth(row/6,edge/16)
                tip = b+t*(.21+.16*sin(17*k+i))-Y*(.13+.08*cos(k+i))-Z*(.11+.07*cos(k))
                if k%3==1:
                    tube([b,b.lerp(tip,.41)-Y*.036,tip+d*.056-Y*.12],[.006,.004,.001],linen,4)
                tube([b,b.lerp(tip,.6)+Z*.051,tip],[.009,.006,.001],thread,4)
        rod(d*.42,cloth(0,1),.044,wood)
        rod(cloth(9,0),cloth(9,1),.038,trim)
    rotor = flush('Four linen sails')
    rotor.location = hub
    rotor.scale = (1.02,)*3
    rotor.driver_add('rotation_euler',1).driver.expression = 'frame * 0.024'


aerial_camera = (0,-24,121)
nests = [(-1.04,8.35,5.95,.89),(.057,9.5,10.15,1),(.94,9,6.85,1.08),
         (2.17,8.6,9.55,.91),(3.2,9.55,7.25,1), (4.06,8.35,10.25,.84)]


def village():
    group('04 • Bough houses and northern galleries')
    platforms = []
    for i,(a,r,h,s) in enumerate(nests):
        p = radial(a)*r+Z*h
        cottage(p,a,s*(.96 if i in (0,5) else 1.04))
        platforms.append(p)
        for sign in (-1,1):
            seat = p+radial(a+pi/2)*sign*1.66*s-Z*.26
            fork = radial(a+.22*sin(4*a))*5.7+Z*(h-1.78)
            rod(seat+radial(a)*1.48,fork,(.175+.032*cos(3*a+sign))*s,trim)
            rod(seat-radial(a)*1.55,fork,(.134+.025*sin(h+sign))*s,wood)
        if i in (1,4):
            q = p+Z*3.98-radial(a)*.81
            for sign in (-1,1):
                for offset in (-1.68,.71):
                    b = p+radial(a+pi/2)*sign*2.29+radial(a)*offset
                    rod(b,b+Z*3.47,.135,trim)
                    rod(b+Z*3.47,b+Z*3.74-radial(a+pi/2)*sign*.56,.14,trim)
            cottage(q,a,.86)
        flush('Bough nest %02d'%i)
    for i,p in enumerate(platforms):
        q = platforms[(i+1)%6]
        d = (q-p).normalized()
        d.z = 0
        d.normalize()
        bridge(p+d*2.86,q-d*2.86,.54+.13*cos(i*4),1.01,wood)
    flush('Suspended walks')
    wet = material('Wet slate',(.074,.117,.125),.23,(3,.052))
    lodges = [(-9.6,12.7,-1.62,.97,.61),(0,16,-3.4,.94,.035),
              (8.72,13.54,-2.38,.79,-.37),(0,15,.18,.82,-.09)]
    landings = []
    for i,(x,y,z,scale,yaw) in enumerate(lodges):
        p = V((x,y,z))
        a = pi/2+yaw
        cottage(p,a,scale)
        landings.append((p+radial(a)*scale,radial(a+pi/2)*2.43*scale))
        outward = radial(a)
        if i<3:
            ledge = p-outward*1.86-Z*.91
            oval(ledge,(3.18,2.39,.84),wet,11,.14)
            oval(ledge-outward*.7-Z*.61,(2.62,2.83,.94),rock[2],9,.15)
        for side in (-1,1):
            b = p+radial(a+pi/2)*side*2.05*scale
            anchor = b-outward*(3.68+.42*sin(i+side))-Z*(3.1+.53*cos(3*i+side))
            tip = b+outward*2.01*scale-Z*.25
            # Tie the outer knee back into competent rock behind the gallery.
            buried = anchor-outward*3.1+Z*.42
            if i<3:
                transverse = radial(a+pi/2)
                sill = b-Z*.49
                box(sill,(4.23*scale,.37,.34),trim,outward,transverse)
                box(anchor,(.86,.73,.92),wet,outward,transverse)
                rod(sill+outward*1.64*scale,anchor+Z*.26,.226,trim)
                rod(anchor,sill-transverse*side*3.86*scale,.118,wood)
            rod(anchor,buried,.29,trim)
            rod(tip,anchor,.19+.024*sin(x+side),wood)
            knee = tip-outward*.34-Z*.18
            heel = b-outward*.76-Z*(1.87+.39*sin(i*3+side))
            rod(knee,heel,.139,wood)
            rod(heel,b-outward*.76-Z*.26,.18,trim)
            if side*x<=0 or i==1:
                rod(heel,anchor,.126,trim)
            box(knee,(.51,.53,.42),iron,outward,radial(a+pi/2))
            rod(knee,knee+outward*.32,.083,gold,8)
            rod(anchor,anchor+radial(a+pi/2)*(-side*2.05*scale),.19,trim)
            rod(tip-outward*.18,tip+outward*.19,.13,gold)
            rod(anchor,anchor+Z*3,.23,trim)
            rod(tip,anchor+Z*2.84,.18,trim)
            rod(b-Z*.3,b-Z*1.18,.15,red)
        if i == 3:
            for dx in (-2,2):
                rod(p+X*dx,p+X*dx-Z*3.58,.13,trim)
        flush('Northern lodge %02d'%i)
    center,span = landings[1]
    for side,(landing,edge) in ((1,landings[0]),(-1,landings[2])):
        bridge(center+span*side,landing-edge*side,.42+.13*side,1,wood)
    # Stair gallery around the east wall joins both levels of the central lodge.
    for j in range(21):
        q = V((2.64,12.192+j*.26,.18-3.58*j/20))
        box(q,(1.08,.286,.13),wood)
        if j%2==0:
            rod(q+X*.49,q+X*.49+Z*1.02,.052,trim)
    rod(V((3.13,12.192,1.2)),V((3.13,17.392,-2.38)),.046,wood)
    flush('Falls crossings')


def crown_mesh(tone,size,rear):
    # Each instanced spray carries folded leaves along branching twigs.
    # Unequal lateral branches carry fans of short, alternate leaf-bearing shoots.
    thickness = []
    arms = 7+int(size*3)+rng.randrange(6)
    opening = rand(-pi,pi)
    droop = rand(-.29,.13)
    for branch in range(arms):
        angle = 2.4*branch+rand(-.47,.47) if branch%3==0 else rand(-1.34,1.34)
        axis = radial(angle)
        side = Z.cross(axis)
        bend = axis*rand(.18,.34)+side*rand(-.18,.18)+Z*rand(-.12,.23)
        tip = axis*rand(.48,1.02)+side*rand(-.24,.24)+Z*rand(-.39,.47)
        tip.x *= 1.26+.58*cos(4*angle+tone)+.23*sin(opening+branch)
        if branch%5==1:
            tip += axis*.24-Z*(.29+.16*cos(opening+branch))
        if branch%4==2:
            tip += axis*.17+Z*(.23*cos(opening+branch))
        tip.y *= (.79 if rear else .66)+.19*sin(branch*3.6+tone)
        tip.z += droop*tip.length+.14*tip.x+.18*sin(branch+tone)-.12*tip.xy.length**2
        tube([V((0,0,0)),bend,tip],[.018,.009,.002],oak,5)
        density = (.66+.54*sin(branch*4.7+opening))*(1-.99*max(0,cos(angle-opening)))
        shoots = max(1,int(density*(182+1170*size**2)*(.87+.31*cos(angle-1.31)+.09*tone)/(arms*9)))
        if rear and density>.14:
            shoots += round(.31*shoots)
        extra = round(.57*shoots) if density>.14 else 0
        for j in range(shoots+extra):
            base = bend.lerp(tip,rand(.42,1) if j>=shoots else
                             rand(.24 if tone<2 else .47,.81 if branch%4==0 else 1))
            sun = min(1,max(0,.43+.46*base.z+.22*base.x+.13*tone))
            u = radial(angle+(-1)**j*rand(.41,1.58))
            end = base+u*rand(.18,.57)+Z*(rand(-.22,.14)+.24*sun+.13*sin(branch+opening))
            end.z -= (.23 if branch%5==1 else .14)*end.length**2
            tube([base,end],[.005/size,.001/size],oak,4)
            for blade in range(9):
                p = base.lerp(end,(blade+1)/9)
                direction = radial(angle+.54*sin(2.4*j+branch)+(-1)**blade*rand(.32,2.16))
                length = rand(.079,.112)*(1-.19*sun*(blade/8)**2)/size
                v = (Z.cross(direction)+Z*(rand(-1.07,1.07)+.68*sin(angle*3+j))*(.76+.37*sun)).normalized()*length*rand(.35,.46)
                d = (direction+Z*(rand(-.93,.92)+.55*(sun-.5)+.41*sin(branch*2.4+opening)-.23*p.length)).normalized()*length
                k = len(verts)
                shade = tone+round(.86*(sun-.58)+.47*p.z+.61*(p.length-.81)+rand(-.55,.55))
                tip_lit = sun>.73 and blade>=5 and cos(4.1*j+branch)>.21
                m = leaves[3 if tip_lit else min(2,max(0,shade-1))]
                # Paired lobes along a folded midrib.
                # Thick basal tissue tapers toward the younger, translucent tips.
                thickness.extend([0.]*(k-len(thickness)))
                verts.append(p)
                thickness.append(1.)
                for t,w in ((.24,.73),(.34,.35),(.51,1),(.63,.48),(.79,.86)):
                    mid = p+d*t-Z*(length*(.15*t*t+.065*w))
                    curl = sin(8*t+blade+branch)
                    wing = v*w+Z*(.081*length*curl)
                    ridge = mid+Z*(length*w*(.11+.052*curl))
                    verts.extend((mid-wing,ridge,mid+wing*(.94+.12*curl)+d*(.041*curl)))
                    tissue = (.83+.21*sun-.061*blade)*(1-.82*t)
                    thickness.extend((tissue,.26+tissue,tissue))
                verts.append(p+d-Z*(.18*length))
                thickness.append(.09)
                for side in (0,1):
                    face((k,k+1+side,k+2+side),m)
                    for a in range(k+1+side,k+13+side,3):
                        face((a,a+3,a+4,a+1),m)
                    face((k+13+side,k+16,k+14+side),m)
    obj = flush('Spray')
    data = obj.data
    data.attributes.new('blade_thickness','FLOAT','POINT').data.foreach_set('value',thickness)
    bpy.data.objects.remove(obj,do_unlink=True)
    return data


def limb(points,widths,n=14):
    path,radii = [],[]
    for i,(a,b) in enumerate(zip(points,points[1:])):
        start = (b-points[max(0,i-1)])*.5
        end = (points[min(len(points)-1,i+2)]-a)*.5
        steps = 12 if n>=100 else 4
        for j in range(steps):
            t = j/steps
            path.append(a.lerp(b,t*t*(3-2*t))+t*(1-t)*((1-t)*start-t*end))
            radius = widths[i]+(widths[i+1]-widths[i])*t*t*(3-2*t)
            radii.append(radius*(1+.079*sin(pi*t)*cos(a.x+2*a.y+i)))
    path.append(points[-1])
    radii.append(widths[-1])
    if n<17 and widths[0]<.9:
        if points[0].z>3:
            for j in range(min(4,len(path))):
                radii[j] *= 1+.38*(1-j/4)**2
        tube(path,radii,oak,n,.19 if widths[0]>.28 else .13)
        if .09<widths[0]<.36 and points[-1].z>10:
            for j in range(2,len(path)-1,2):
                b = path[j]
                axis = radial(b.x*2+j*2.4)
                bud = b+axis*(.45+.31*sin(b.y+j))+Z*(.28+.38*cos(j+b.x))
                tube([b,b.lerp(bud,.58)-Z*.12,bud],[.039,.021,.005],oak,5)
                tip = bud+Z*.24-axis*.17
                tube([b.lerp(bud,.58)-Z*.12,tip],[.016,.004],oak,4)
                if sin(j+b.x)>.12:
                    tube([bud,bud+axis*.18,tip+axis*.61+Z*.12],[.009,.006,.001],oak,4)
        return
    # Transport the cross section along major forks so grooves follow the bend.
    fork = n<100
    n = 80 if fork else n
    u,v = X,Y
    rows = []
    for j,(p,r) in enumerate(zip(path,radii)):
        if fork:
            tangent = (path[min(j+1,len(path)-1)]-path[max(0,j-1)]).normalized()
            v = tangent.cross(u if j else tangent.orthogonal()).normalized()
            u = v.cross(tangent)
        row = []
        for i in range(n):
            a = tau*i/n
            phase = a+.041*p.z+.062*sin(.51*p.z)+.038*sin(6*a+.63*p.z)
            if fork:
                phase += .29*sin(path[0].x+path[0].y)+.112*sin(.31*j+path[0].y)+.016*j
            groove = max(0,cos(23*phase+1.7*sin(5*phase)))**5
            relief = .055*sin(9*phase)+.035*cos(16*phase)-(.61 if p.z<4 else .51)*groove-.039*max(0,cos(39*phase+.9*sin(3*p.z+7*a)))**6
            # Raised callus surrounds a recessed scar on the compression side.
            if fork:
                collar = max(0,1-abs(j-1.9-.93*sin(2*a+path[0].x))/5.1)**2
                relief += .123*sin(3*phase+.24*j)+.084*cos(2*a-.33*j)
                relief += .087*cos(a+.31*p.z+path[0].x)*sin(pi*j/(len(path)-1))
                relief += collar*(.52+.21*cos(3*a+path[0].x)+.31*sin(a+path[0].y))
            else:
                relief += .032*sin(61*phase+2.8*sin(2*p.z+11*a))+.024*cos(97*phase+5*p.z)
                relief += .42*max(0,1-p.z/5.4)**2*max(0,cos(7*phase+.31*p.z))**2
                wound = ((p.z-3.16+.29*sin(4*a))/.78)**2+26*(1-cos(a-1.86-.16*p.z))
                relief += .12*max(0,1-abs(wound-1)*2.8)-.26*max(0,1-wound)
                scar = ((p.z-5.35)/1.34)**2+14*(1-cos(a+1.18))
                relief += .19*max(0,1-abs(scar-1)*2)-.69*max(0,1-scar)**.71
                relief += .07*sin(8*p.z+3*a)*max(0,1-abs(p.z-8)/1.14)
            row.append(p+(u*cos(a)+v*sin(a))*r*max(.23,1+relief))
        rows.append(row)
    def bark(j,i):
        q = rows[j][i]
        if not fork and ((path[j].z-5.35)/1.34)**2+14*(1-cos(tau*i/n+1.18))<.73:
            return endgrain
        shade = (q-path[j]).normalized()
        wetness = .32*shade.z-.21*shade.y+.46*terrain.noise(q*.32)+.24*max(0,1-q.z/8)
        recess = 1-(q-path[j]).length/radii[j]
        sheltered = recess>.058 or (fork and j<5 and shade.z>.39)
        if sheltered and q.z<16 and terrain.noise(q*1.15)+wetness>.23+.014*q.z:
            return moss
        return oak
    loft(rows,bark,True)


def great_oak():
    group('05 • The Great Oak')
    state = rng.getstate()
    sizes = (.35,.63,1.02,1.58,2.34,3.4)
    sprays = [[crown_mesh(tone,size,j>=4) for j,tone in enumerate((0,1,2,3,1,2,2,3))] for size in sizes]

    def spray_instance(name,p,tone,scale):
        # Limit every principal stretch to keep blade lengths within 5–13 cm.
        variant = min(range(len(sizes)),key=lambda i: abs(sizes[i]-sum(scale)/3))
        size = sizes[variant]
        # Reserve the denser variants for rear leaders and exposed crown tips.
        exposure = .075*(p.z-17)+.039*p.y-.019*p.x+.25*sin(p.x*3.7+p.y*2.1+p.z)
        outer = p.xy.length>10 and sin(p.x+.61*p.y)>-.58
        choice = tone+(4 if outer or (p.xy.length>6 and (p.y>2 or exposure>.48)) else 0)
        ob = place(name,sprays[variant][choice],p)
        lean = .12*sin(1.7*p.x+.83*p.y+p.z)
        ob.scale = tuple(max(.8*size,min(1.19*size,s*factor))
                         for s,factor in zip(scale,(1+lean,1-lean,1+.55*lean)))
        return ob

    rng.setstate(state)
    landmarks = [(V((11.6,-5.59,6)),4.6),(V((0,-4,2)),2.25)]
    landmarks.extend([(V((-7.23,-4.7,6)),3.4),(V((3.9,-6.8,9)),2.9)])
    for a,r,h,s in nests:
        landmarks.append((radial(a)*r+Z*(h+2.6),2.49*s))
    mill_roof = V((11.6,-3.65,8.9))
    mill_ray = (V(aerial_camera)-mill_roof).normalized()
    aerial = landmarks+[(mill_roof,2.35)]+[(V((x,y,z)),1.9) for x,y,z in
                        ((-9,13,1),(0,15,3.2),(9,13,1),(-4.6,16,-1.6),(4.6,16,-1.6))]
    windows = [(roof,(V(eye)-roof).normalized(),clearance*(.91 if eye==aerial_camera else .612),eye==aerial_camera)
               for eye in (aerial_camera,(22,-89,24),(-3,-118,-13.05),(-3,114,5),
                           (105,-24,11),(-105,-6,11))
               for roof,clearance in (aerial if eye==aerial_camera else landmarks)]

    gap_sprays = []
    def tuft(p,r,tone,leader=None):
        # Slide the spray within reach of its twig. Only trim the remaining intrusion.
        if p.z>8:
            exposure = min(1,max(0,(p.z-13-.26*p.y+.19*p.x)/10))
            # Keep sky slots between leaders and broaden the sunward fans.
            gap = max(0,terrain.noise(V((.26*p.x,.26*p.y,.043*p.z)))*1.9)
            age = min(1,max(0,(r-1)/2.4))
            r *= max(.33,1.08+.19*exposure+.24*sin(p.x*.72+p.y)-1.02*gap-.13*age)
            if p.xy.length<6:
                r *= (1.04 if p.z>17 else .71)+.16*cos(.81*p.x-.44*p.y)
            elif p.xy.length>10:
                r *= .98
            if exposure<.22 or (p.xy.length<6 and p.z<16):
                tone = 0
            elif exposure>.61:
                tone = 3 if tone==3 and exposure>.83 else 2 if tone else 1
        anchor = p
        if leader is not None:
            p = anchor-leader.normalized()*r*(.28+.23*cos(p.y*.74+p.x))+Z*(.94*sin(p.x*.59+p.y*.87)+.39*cos(p.y*2))
        for step in range(3):
            worst = 0
            for roof,ray,clearance,top in windows:
                delta = p-roof
                depth = delta.dot(ray)
                if depth < -r:
                    continue
                lateral = delta-ray*depth
                gap = clearance-lateral.length
                intrusion = gap+r*(1.14 if top else .88)
                if intrusion>worst:
                    worst = intrusion
                    shift = lateral.normalized() if top else Z
            if not worst:
                break
            if step==2:
                r = max(.34*r,r-.86*worst)
                break
            offset = p-anchor+shift*worst
            p = anchor+offset.normalized()*min(offset.length,.63*r)
        r = min(r,max(.55,(29-p.z)*.86))
        if p.z>mill_roof.z:
            clearance = (p-mill_roof).cross(mill_ray).length-1.25
            r = min(r,max(.35*r,clearance*.71))
        if (p-anchor).length>.22:
            tube([anchor,anchor.lerp(p,.58)+Z*.14,p],[.048,.022,.006],oak,5)
        tier = 0 if p.z<16 else 1 if p.z<21 else 2
        scale = (r*1.14,r*rand(.65,.99),r*rand(.73,1.06)*(1+.08*tier))
        ob = spray_instance('Sun leaves',p,tone,scale)
        if r>1.15 and p.z>17 and (p.y>2 or abs(p.x)<7):
            gap_sprays.append((p,r,tone))
        direction = leader if leader is not None else p
        ob.rotation_euler = (rand(-.56,.56),rand(-.32,.29)+.18*min(1,p.xy.length/13),rand(-.71,.71)+atan2(direction.y,direction.x))
    spine = [V(p) for p in [(0,0,-.4),(0,0,1.4),(-.74,.2,3.5),(.36,.74,6),
                             (1,-.42,8),(-.58,-.34,11),(-.93,.88,14),(.4,0,17),(0,0,21)]]
    limb(spine,[3.32,2.66,2.04,1.66,1.43,1.21,.99,.74,.21],288)
    for i in range(19):
        a = i*tau/19+.11*sin(4.6*i)
        d = radial(a)
        if d.y<-.81:
            continue
        foot = radial(a+.45*sin(3*a))*4.1+Z*.29
        if foot.y < -3:
            foot.x = max(2.96,abs(foot.x))*(1 if foot.x>0 else -1)
        flare = .87+.33*cos(2.46*i)
        limb([spine[2]+radial(a-.38)*1.43+Z*(flare-.62),radial(a-.13)*2.77+Z*1.59,foot,radial(a+.11)*rand(5,6.4)-Z*.14],
             [1.52*flare,1.73*flare,1.24*flare,.18])
        if i in (1,7,10,18):
            path = [foot.lerp(radial(a+.09*sin(5*t))*14.1-Z*.32,t)
                    +Z*(.41*sin(t*9)-.58*t+.35) for t in (j/12 for j in range(13))]
            toe = radial(a-.08)*13.6-Z*2.3
            limb(path+[toe,radial(a+.06)*9.4-Z*5.8],
                 [1.08-.043*j for j in range(13)]+[.47,.054],17)
            for side in (-1,1):
                fork = path[8+side]
                knee = fork+Z.cross(d)*side*1.73+d*1.34
                tube([fork,knee,knee+d*1.1-Z*.58,toe+Z.cross(d)*side*2.2],
                     [.39,.26,.14,.026],oak,9,.13)
        limb([d*2.65+Z*1.07,foot+radial(a+1.4)*.52,radial(a+.43)*5.54],[.53,.29,.028])
    for a,r,h,s in nests:
        d = radial(a)
        # Arch the low southeast support above the cedar doorway and its stone trim.
        elbow = radial(a-.39)*3+Z*(h-3.22+.62*sin(3*a))
        if d.x>0 and d.y<0:
            elbow.z = max(elbow.z,4.1)
        limb([Z*(h-4),elbow,radial(a+.22*sin(4*a))*5.7+Z*(h-1.78),
              d*r+Z*(h-.59),d*(r+2)+Z*(h-.38)],[.93,.79,.63,.41,.12])
        side = Z.cross(d)
        limb([radial(a+.22*sin(4*a))*5.7+Z*(h-1.78),
              d*(r-.6)+side*1.72+Z*(h-1.1),d*(r+1.7)+side*2+Z*(h-.26)],
             [.51,.33,.086])
    # Short buttress ridges merge into the bole at unequal heights.
    for i in range(9):
        a = 2.4*i
        path = [p+radial(a+.12*sin(j*1.47+i))*r
                for j,(p,r) in enumerate(zip(spine,[3.17,2.51,1.94,1.52,1.32,1.09]))]
        limb(path[:4+i%3],[.38,.27,.17,.091,.064][:3+i%3]+[.023],9)
    # Offset scaffold forks along the bole, favouring two long lateral leaders.
    leaders = []
    for i,(x,y,h,r) in enumerate([(-13.8,2,15.1,2.42),(-15,6,20.8,3.76),
            (-5,11,18.5,2.19),(12,6,17.7,3.81),(-2,3,25.1,3.42),(16.3,1,14.3,2.31)]):
        tip = V((x+.94*sin(2.3*i),y+1.83*sin(3.8*i),h+.93*cos(1.72*i)))
        leaders.append(tip)
        d = V((x,y,0)).normalized()
        side = Z.cross(d)
        base = spine[(4,5,5,5,7,4)[i]]
        b = base.lerp(tip,.59+.094*sin(i*3.7))+side*(1.15+2.04*sin(i*4))-Z*(.41+1.44*cos(i*2))
        elbow = base.lerp(b,.46)-side*(1.67+.91*cos(i))-Z*(.24+1.36*sin(i*2))
        load = (.73,1.23,.72,1.16,.69,.67)[i]
        limb([base,elbow,b,tip-d*1.3-Z*1.56,tip],[1.28*load,.86*load,.54*load,.32*load,.092],17)
        limb([base-Z*2.4,base+d*.93-Z*1.11,elbow-side*.54,elbow.lerp(b,.68)],
             [.58,.54,.29,.046],12)
        # Flared collars and splintered heartwood at storm breaks.
        limb([elbow-d*.54,elbow+Z*.32,elbow+side*.54+Z*.86],[.82,.59,.29],17)
        stub = elbow+side*(.87+.33*sin(i*4))+Z*(1.42+.48*cos(i*2.1))
        if i in (0,2,3,5):
            snag = stub+side*(1.51+.46*sin(i))-d*.56+Z*(1.07+.51*cos(i))
            tube([stub,snag-Z*.41,snag],[.17,.086,.027],endgrain,7,.16)
            tube([snag-Z*.41,snag+d*.81],[.054,.014],endgrain,5)
        tube([elbow+side*.54+Z*.86,stub],[.31,.24],oak,13,.21)
        for j in range(8):
            offset = radial(j*tau/8)*.17
            tube([stub+offset-Z*.09,stub+offset*1.21+Z*(.34+.32*sin(j*5+i))],[.082,.013],wood,5)
        if i in (1,3,4):
            high = tip+X*(1.8+sin(i))+Z*(2.32+1.04*cos(i*2))
            limb([tip,tip.lerp(high,.55)-X*.62,high],[.25,.14,.034],9)
            state = rng.getstate()
            tuft(high,r*.54,1)
            tuft(high+X*1.46+Z*.32,r*.32,1)
            rng.setstate(state)
        # Carry foliage back toward the bole on unequal lateral forks.
        state = rng.getstate()
        for j in range(4):
            joint = elbow.lerp(b,.17+.24*j+.086*sin(i+4*j))
            bud = joint+side*((-1)**j*(2.13+.91*sin(i+j)))+Z*(1.93+1.21*cos(3*i+j))
            bud += d*(1.24*sin(2.7*j+i))
            girth = .14+.039*(bud-joint).length
            crook = joint.lerp(bud,.54)-d*.52
            twist = side*(.39*sin(i+4*j))+d*(.52*cos(3*i+j))
            limb([joint,joint.lerp(crook,.53)+twist,crook,bud],
                 [girth,girth*.81,girth*(.47+.13*cos(i+j)),.018],10)
            if j%2==i%2:
                fork = crook+side*(-1)**j*(1.36+.56*sin(i))+Z*.64
                limb([crook,fork-twist-Z*.41,fork,bud.lerp(fork,.62)+Z*.83],
                     [.16,.114,.068,.009],8)
            tuft(bud,1.74+.59*cos(3*j+i),j%2,bud-joint)
            tuft(crook,1.12+.51*sin(i-j),2,bud-joint)
            if j==1 or (j==2 and i%2):
                inward = bud.lerp(spine[7],.44)+side*.63+Z*.51
                limb([bud,bud.lerp(inward,.54)-Z*.39,inward],[.098,.05,.008],7)
                tuft(inward,2.01+.41*sin(i),0,inward-bud)
            if j in (1,2):
                runner = bud.lerp(tip,.42)+side*.63-Z*.57
                limb([bud,bud.lerp(runner,.6)+Z*.48,runner],[.13,.065,.014],7)
                tuft(runner,1.61+.37*cos(i+j),i%2)
        # Thin lateral fans span adjacent leaders, leaving gaps on shaded forks.
        for j in range(5):
            root = b.lerp(tip,.13+.15*j)
            sun = .5+.5*(side*(-1)**j).dot(radial(radians(63)))+.13*sin(j*3+i)
            if sun<.28:
                continue
            end = root+side*(-1)**j*(1.3+1.8*sun)+Z*(.51+sin(i+j*3))
            fork = root.lerp(end,.57)+d*.46
            tube([root,fork,end],[.103,.048,.008],oak,6)
            tuft(end,.68+.72*sun,1 if sun>.6 else 0)
            twig = fork-d*.72+Z*.48
            tube([fork,twig],[.034,.006],oak,5)
            tuft(twig,.53+.31*sun,0)
            if j%3==1:
                lateral = twig+side*(.91*sin(i+j))+Z*(.61+.48*sun)
                tube([twig,twig.lerp(lateral,.45)+d*.29,lateral],[.043,.021,.004],oak,5)
                tuft(lateral,.74+.49*sun,1,lateral-twig)
            if sun>.54:
                shoot = fork.lerp(end,.42)+d*(.61+.41*sin(i+j))+Z*.39
                tube([fork,fork.lerp(shoot,.58)-Z*.17,shoot],[.047,.026,.004],oak,5)
                tuft(shoot,.56+.37*sun,1,shoot-fork)
        rng.setstate(state)
        # Short epicormic shoots cluster at sheltered north-facing crotches.
        if elbow.y>0:
            for j in range(3):
                shoot = elbow+side*(j-1)*.89+d*.47+Z*(1.14+.43*cos(i+j))
                tube([elbow,shoot-Z*.53,shoot],[.092,.043,.009],oak,6)
                tuft(shoot,.71+.19*sin(i+j),1,shoot-elbow)
            rng.setstate(state)
        # Upright renewal shoots grow from the lit side of the older scaffold.
        state = rng.getstate()
        for j in range(5):
            root = elbow.lerp(b,.18+.19*j)
            bud = root+side*rand(-2.1,1.6)+Z*rand(1.65,5.31)+d*rand(-.3,1.4)
            bend = root.lerp(bud,.58)+side*.54*sin(i+j)
            limb([root,bend,bud],[.16,.081,.012],8)
            tuft(bud,rand(1.43,2.35),i%2,bud-bend)
            tuft(bend+Z*.32,rand(.93,1.62),3)
        rng.setstate(state)
        # Broad leaders, lateral fans and small pendulous sprays.
        tuft(tip,r*(1.06 if h>20 else .97),i%2,tip-b)
        tuft(b.lerp(tip,.68)-Z*.31+side*.82,r*.81,0,tip-b)
        tuft(tip+d*r*.53+Z*(1.26*sin(i*4)-.44),r*.65,1)
        tuft(b.lerp(tip,.36)+Z*(1.38+.92*sin(i))-side*.9,r*.72,3,tip-b)
        tuft(tip-d*r*.83+side*r*.48+Z*1.46,r*.72,1,elbow-tip)
        for j in range(5):
            q = tip+side*rand(-r,r)+d*rand(-1,1.4)+Z*rand(-1.65,2.45)
            if j==0:
                q = b+side*1.93+Z*1.96
            if any((q.xy-(radial(a)*radius).xy).length<2.85 for a,radius,_,_ in nests):
                q += side*2.6
            if j==4 and i in (0,1,3,5):
                q = tip+d*(3.55+.69*sin(i))-side*1.4-Z*(2.52+1.05*cos(i))
            fork = b.lerp(q,.56)-Z*(.86+.47*cos(3*j+i))+side*(.94*sin(i+j))
            limb([b,fork,q],[.31,.17,.038],10)
            if j in (1,3):
                bud = fork.lerp(q,.54)+side*(1.1 if j==1 else -1.3)-Z*(1.2 if d.dot(q)>13 else -.58)
                limb([fork,fork.lerp(bud,.6)+Z*.36,bud],[.115,.068,.013],7)
                state = rng.getstate()
                tuft(bud,.88+.21*cos(i+j),i%2)
                rng.setstate(state)
            tuft(q,r*rand(.28,.43) if j==4 else r*rand(.39,.61),int(q.z>h),q-fork)
            if j in (0,2,3) and (i+j)%3==1:
                state = rng.getstate()
                tuft(fork.lerp(q,.37),r*(.32+.09*sin(i+j)),i%2,q-fork)
                rng.setstate(state)
            spur = fork+side*(-1)**j*1.23+Z*rand(.66,1.64)
            limb([fork,spur-Z*.55,spur],[.14,.08,.021],8)
            tuft(spur,r*rand(.21,.34),i%2,spur-fork)
            if j==2 and i in (0,2,5):
                split = spur+d*1.36+side*.58
                tube([spur,split,split+d*1.48-Z*.27],[.085,.052,.012],endgrain,6)
                tube([split,split+side*.76+Z*.62],[.045,.007],wood,5)
            if j%2==0:
                twig = spur+side*(1.15*cos(i+j))+d*.84+Z*.63*sin(i*3+j)
                limb([spur,spur.lerp(twig,.52)+Z*.18,twig],[.065,.041,.012],6)
                state = rng.getstate()
                tuft(twig,.51+.13*cos(i+j),1)
                rng.setstate(state)
        # Tapered pendant shoots on the exposed edge of each fan.
        if d.dot(tip)>10:
            state = rng.getstate()
            for j in range(3):
                root = tip+side*r*(j-1)*.52
                arch = root+d*r*.56+Z*.32
                end = arch+d*rand(.48,1.21)-Z*rand(1.25,3.89)
                limb([tip,root+d*.43,arch,end],[.12,.097,.062,.012],7)
                for k in range(3):
                    q = arch.lerp(end,k*.5)+side*.18*sin(i+j+k)
                    s = (1.12-.26*k)*rand(.72,1.21)
                    shoot = spray_instance('Sunlit tips',q,2,(s,.86*s,1.18*s))
                    shoot.rotation_euler = (.28*sin(j),.21*k,d.to_track_quat('X','Z').to_euler().z)
            rng.setstate(state)
        if i in (0,2,5):
            for j in range(7):
                q = tip+side*rand(-1.67,1.67)+d*rand(.6,1.8)
                tube([tip,tip.lerp(q,.55)+Z*.16,q],[.065,.038,.014],oak,5)
                length = rand(1.4,4.2) if i!=2 else rand(1.4,3.3)
                if j%4==0:
                    for k in range(3):
                        spray = spray_instance('Trailing oak',q-Z*(.52*k)+side*.21*sin(j+k),k%2,
                                               (.63-.14*k,.46-.09*k,.85-.12*k))
                        spray.rotation_euler = (.23,.63,j*2.4)
                def vine(t):
                    return q-Z*length*t+side*(.092*sin(5*t+j)*t)+(X*.12+Y*.29)*t*t
                tube([vine(k/8) for k in range(9)],.028,leaves[0],5)
                for k in range(10):
                    t = k/10
                    w = (.12-.088*t)*(.74+.26*cos(j*4+i))
                    oval(vine(.32+.68*t)+X*.09*sin(k),(w,w,.22),violet[k%2],5,.17)
    # Keep the middle crowns offset from the upper leader and rear gallery.
    state = rng.getstate()
    for i,(x,y,z,r) in enumerate([(-14,5,15,2.5),(-7,4,21.2,3.3),
            (-3,-1,20.7,3.2),(1,2,23.3,3.4),(4,3,19.8,3.2),
            (14,5,14.9,2.8),(-6,9,15,2.4),(1,11,14.6,2.2)]):
        q = V((x,y,z))
        base = spine[6 if z<20 else 7]
        side = Z.cross(q-base).normalized()*(-1)**i
        elbow = base.lerp(q,.64)+side*(1.2+.8*sin(i))-Z*1.62
        limb([base,base.lerp(elbow,.48)-Z*.6,elbow,q],[.56,.39,.23,.05],12)
        tuft(q,r*(.94+.28*sin(i*3.7)),i%2)
        tuft(elbow.lerp(q,.62)-Z*.65,r*.76,3)
        tuft(q-side*r*.52+Z*.84,r*.84,1)
        arch = q+side*r*.68+Z*.46
        end = arch+side*.81-Z*(1.84+.69*sin(3*i))
        limb([elbow,q-Z*.46,arch,end],[.19,.13,.067,.013],8)
        for k in range(3):
            tuft(arch.lerp(end,k*.5),r*(.56-.14*k),2)
    # Overlapping sprays follow the upper forks across the north gallery.
    for i in range(11):
        q = V(((i-5)*2.46+.91*sin(3.7*i),6.8+2.6*cos(i*1.32),22.6-.71*abs(i-5)+1.61*sin(i*2)))
        fork = spine[6].lerp(spine[7],.5+.47*cos(i*2.31))
        elbow = fork.lerp(q,.53+.13*cos(i*4))+X*(1.83*sin(i*2.7))-Z*(1.12+.48*sin(i))
        limb([fork,elbow,q],[.36,.21,.038],9)
        tuft(elbow.lerp(q,.74)-Z*.64,2.18,1,q-elbow)
        tuft(q,2.61+.44*sin(i*2.4),2 if i%3 else 1,q-elbow)
        tuft(q+Y*(.81+.63*cos(i))+Z*1.16,1.49,3)
    # Sheltered shoots occupy only the leeward crotches.
    for i,angle in enumerate((.39,.88,2.36,2.78)):
        d = radial(angle)
        q = spine[7]+d*(3.1+.72*cos(3*i))+Z*(3.15+1.34*sin(4*i))
        tuft(q,1.95,3)
        tuft(q+d*1.36+Z*1.45,1.72,1)
        tuft(q+d*2.16-Z*.62,1.25,2)
    for sign in (-1,1):
        root = leaders[1 if sign<0 else 3]
        for j in range(3):
            q = V((sign*(12.6+2.12*j),1.6+1.26*sin(4*j),21.7-1.74*j+.66*sign))
            limb([root,root.lerp(q,.56)+Z*.84,q],[.31,.19,.038],10)
            tuft(q-Z*1.36,2.15,3)
            tuft(q,2.58,j%2)
            tuft(q+X*sign*1.8-Y*.75-Z*.38,1.84,1)
    # Near-side fans fill the crown in profile, above the south gables.
    for i in (0,2,3,5,6):
        q = V(((i-3)*3.62,-3.6+1.36*cos(i*3),20.8-1.05*abs(i-3)+2.24*sin(i*4)))
        elbow = spine[7].lerp(q,.64)-Z*1.34
        limb([spine[7],elbow,q],[.42,.27,.05],11)
        tuft(q-Z*1.36,2.74,3)
        tuft(q,2.52,i%2)
        tuft(q-Y*1.69+X*.93+Z*.71,1.51,1)
        tuft(q-Y*2.3-Z*.89,1.68,2)
    # Three overlapping leaders across the hollow, above the balcony sightlines.
    for i,(x,y,h,r) in enumerate(((-8.4,3.5,19.4,3.7),(-1.1,1.1,24.6,4.2),(7.1,4.3,18.9,3.7))):
        apex = V((x,y,h))
        base = spine[6+i%2]
        tuft(apex-Z*1.75,r*.86,3)
        tuft(apex,r,0)
        # Inner forks carry shade foliage across the gaps between outer leaders.
        for k in range(4):
            fork = base.lerp(apex,.47+.11*k)
            bud = fork+radial(k*2.4+i)*2.52+Z*(1.16+.67*sin(k+i))
            limb([base,fork,bud],[.23,.14,.019],8)
            tuft(bud,1.62+.46*cos(k+2*i),k%2)
        for j in range(5):
            d = radial(j*tau/5+i*.91+.38*sin(4*j+i))
            side = Z.cross(d)
            tip = apex+d*r*(.71+.14*sin(j*4+i))+Z*(1.25*sin(j*2+i)+.48)
            elbow = base.lerp(tip,.62)+side*1.34-Z*.88
            limb([base,base.lerp(elbow,.58)-side*.82,elbow,tip-d*.86-Z*.75,tip],
                 [.46,.36,.24,.13,.025],11)
            tuft(tip,r*(.51+.17*cos(i+4*j)),1 if j%3 else 0,tip-elbow)
            end = tip+d*1.04+side*.62-Z*(1.42+.83*cos(j+i))
            limb([tip,tip+d*.77+Z*.22,end],[.11,.073,.012],7)
            tuft(end,r*.32,2)
    # Bridge the sparsest directions between leaders with overlapping lateral forks.
    candidates = sorted(gap_sprays,key=lambda item: item[0].xy.length+abs(item[0].z-20))
    count = round(.14*len(candidates))
    for i in range(count):
        base,r,tone = candidates[i*len(candidates)//count]
        buds = [base+radial(i*2.4+k*1.57)*r*.84+Z*(.25+1.17*sin(i+k)) for k in range(4)]
        bud = max(buds,key=lambda b:min((b-q).length-.57*w for q,w,_ in gap_sprays)-.31*b.xy.length)
        limb([base,base.lerp(bud,.54)-Z*.29,bud],[.086,.047,.009],7)
        tuft(bud,r*(.88+.14*cos(i*4)),max(1,tone),bud-base)
    rng.setstate(state)
    flush('Twisted bole and scaffold limbs')
    p = V((0,-3.32,1.43))
    for sign in (-1,1):
        limb([V((-.38,-1.32,4.9)),p+X*sign*.84+Z*1.53+Y*.66,
              p+X*sign*1.66+Z*.46,p+X*sign*1.83-Z*.81-Y*.24,
              p+X*sign*2.45-Y*1.62-Z*1.36],[.67,.59,.47,.62,.075])
        for j in range(3):
            box((sign*(1.39-j*.24),-3.61-j*.42,.15),(.54,.41,.24),paving)
    rod(p+Y*1.58,p,1.56,oak,48)
    loop(p-Y*.08,1.59,.235,oak,X,Z)
    for j in range(13):
        a = pi*j/12
        outward = X*cos(a)+Z*sin(a)
        box(p+outward*(1.73+.033*cos(5*j))-Y*(.19+.019*sin(4*j)),(.42,.46,.46 if j==6 else .32),paving,
            X*sin(a)-Z*cos(a),Y,outward)
    rod(p,p-Y*.11,1.29,trim,48)
    for j in range(-6,7):
        h = sqrt(1.14**2-(j*.171)**2)
        box(p-Y*.16+X*j*.171,(.153,.118,h*2),wood)
    loop(p-Y*.14,1.37,.145,trim,X,Z)
    loop(p-Y*.23,1.16,.067,trim,X,Z)
    for h in (-.51,.43):
        box(p-X*.74-Y*.245+Z*h,(.63,.06,.105),iron)
        for x in (-.96,-.53):
            oval(p+X*x-Y*.29+Z*h,(.044,)*3,gold)
        pin = p-X*1.021-Y*.287+Z*h
        rod(pin-Z*.108,pin+Z*.108,.043,gold,10)
    latch = p+X*.71-Y*.238-Z*.19
    box(latch,(.116,.041,.254),iron)
    oval(latch-Y*.057,(.047,.065,.048),gold)
    loop(latch-Y*.107-Z*.074,.079,.014,gold,X,Z)
    rod(p+Z*.46-Y*.22,p+Z*.46-Y*.26,.302,panes[1],32)
    rod(p+Z*.46-Y*.268,p+Z*.46-Y*.274,.295,glass,32)
    loop(p+Z*.46-Y*.27,.312,.048,trim,X,Z)
    for i in range(2):
        box((0,-3.87-i*.54,.22-i*.092),(2.48+i*.31,.66,.18),paving)
    for side in (-1,1):
        q = p+X*side*1.65-Y*.65+Z*.51
        rod(q+Y*.69+Z*.46,q+Z*.46,.067,trim)
        tube([q-Z*.32,q-Z*.23,q+Z*.24,q+Z*.42],[.14,.23,.23,.12],light,12)
        for h in (-.27,.28):
            loop(q+Z*h,.214,.053,gold)
        lamp = bpy.data.lights.new('Porch flame','POINT')
        lamp.energy,lamp.color,lamp.shadow_soft_size = 29,(1,.58,.26),.49
        place('Cedar sconce',lamp,q-Y*.23)
    for i in range(12):
        center = V((-1.42*sin(i*.45),-4.98-i*.64,.124 if i<9 else .06))
        for side in (-1,1):
            oval(center+X*side*.52,(.68,.43,.108),paving if i%3 else rock[3],9,.08)
    for side in (-1,1):
        for j in range(7):
            q = V((side*(1.91+.39*sin(j*2.4)),-4.49-.19*j,.12))
            tip = q+Z*(.21+.12*cos(j*3))+X*.09*side
            rod(q,tip,.026,moss,5)
            oval(tip,(.105,.093,.083),cream if j%3 else gold,6)
    flush('The round cedar door')
    for i in range(265):
        p = radial(rand(0,tau))*rand(10.9,13.55)
        if (p.y<-9 and abs(p.x)<2) or (p-V((11.6,-3.65,0))).length<2 or (p.x<-10 and abs(p.y+4)<1.4) or (p.y>10 and abs(abs(p.x)-5)<1.3):
            continue
        if terrain.noise(p*.33)<-.18:
            continue
        r = rand(.23,.84)
        tuft(p+Z*r*.2,r,0)
        for j in range(int(4*max(0,terrain.noise(p*.73)+.27))):
            oval(p+radial(j*2)*r*.4+Z*r*.73,(.083,.082,.09),rng.choice(flowers),5)
    flush('Rim wildflowers')


skiff_center = V((15,-64,SEA))


def skiff_hull(t,h,side):
    beam = (.105+.93*(1-t*t))*(1-.17*t)
    return skiff_center+X*(2.92*t)+Y*(side*beam*(.41+.59*h))+Z*(-.36+h*1.09+.38*t*t+.14*t**3*h)


def regatta():
    # Six-metre clinker hull alongside a staggered basalt breakwater.
    wet_pier = material('Basalt quay',(.032,.039,.044),.19,(3,.045))
    p = skiff_center
    for course in range(5):
        for i in range(8):
            for j in range(2):
                b = p+X*((i-3.5+.5*(course%2))*1.15)+Y*(1.66+j*.81)+Z*(course*.47-.98)
                b.z += .026*sin(4*i+j+course)
                box(b,(1.129,.8,.46),rock[(i+course+j)%4] if course>2 and (course>3 or sin(i*2.3+j)<.46) else wet_pier)
                if course==2 and j==0:
                    foot = b-Y*.41
                    tube([foot+X*(k*.18)+Z*(.18+.09*sin(4*k+i)) for k in range(-3,4)],
                         [.031+.046*cos(k+i)**2 for k in range(7)],moss,5)
                    oval(foot-Z*.17,(.69,.43,.31+.14*sin(i)),wet_pier,7,.27)
    for sign in (-1,1):
        bollard = p+X*sign*3.68+Y*1.57
        rod(bollard+Z*.94,bollard+Z*1.89,.123,trim)
        rod(bollard+Z*1.81,bollard+Z*1.91,.17,iron)
        cleat = skiff_hull(sign*.81,1,1)+Z*.068
        rod(cleat-X*.18,cleat+X*.18,.045,iron,6)
        line = [cleat.lerp(bollard+Z*1.66,t)-Z*((.52+.16*sign)*t*(1-t)) for t in (j/12 for j in range(13))]
        tube(line,.043,cream,6)
        for turn in range(3):
            loop(bollard+Z*(1.54+.059*turn),.145,.031,cream)
        # Rope fenders hang between the clinker hull and the quay.
        hook = p+X*sign*1.14+Y*1.29+Z*1.11
        tube([hook,hook-Y*.17-Z*.26,hook-Y*.19-Z*.95],[.038,.126,.112],trim,8)
        for turn in range(6):
            loop(hook-Y*.18-Z*(.36+.092*turn),.121,.043,cream)
    flush('Basalt landing')
    hull = skiff_hull
    tube([hull(1,0,0),hull(1,.72,0)+X*.09,hull(1,1,0)+X*.17+Z*.21],
         [.11,.094,.064],trim)
    tar = material('Wet planking',(.046,.028,.018),.15,(6,.009))
    for side in (-1,1):
        # A dark band follows the loaded waterline across the rising strakes.
        stain = []
        for k in range(-11,12):
            t = k/12
            level = (.36-.38*t*t)/(1.09+.14*t**3)
            stain.append(hull(t,level+.062+.018*sin(4*k+side),side)+Y*side*.086)
        tube(stain,[.042+.026*sin(k*2+side) for k in range(len(stain))],tar,6)
        for j in range(7):
            path = [hull(k/12,j/6,side) for k in range(-12,13)]
            if j==6:
                tube(path,.084,cream)
                continue
            rows = [[q+Y*side*y+Z*z for y,z in ((-.03,-.012),(.036,0),(.129,.204),(.07,.204))]
                    for q in path]
            loft(rows if side>0 else rows[::-1],red if j==5 else wood if j>1 else tar)
        for k in range(-9,10,3):
            tube([hull(k/12,j/6,side)-Y*side*.038 for j in range(7)],.038,trim,5)
    for sign in (-1,1):
        for j in range(3):
            box(hull(sign,j/3,0)+Z*.17,(.12,.32,.36),trim)
        box(p+X*sign*1.23+Z*.4,(.37,1.53,.074),wood)
    for k in range(4):
        loop(p-X*1.23+Z*(.46+.029*k),.157,.018,cream)
    for sign in (-1,1):
        grip = p+X*sign*.92+Y*.75+Z*.68
        blade = p-X*sign*1.79-Y*1.15+Z*.89
        rod(grip,blade,.037,wood)
        tube([blade,blade+X*sign*.24+Y*.16,blade+X*sign*.47+Y*.32],[.087,.106,.038],cream,6)
    flush('Moored fishing boat')


def flight():
    feather = material('Gull mantle',(.51,.54,.55),.81,leaf=True)
    for i in range(14):
        p = V((rand(-41,-19),rand(9,42),rand(6,17))) if i<9 else V((rand(16,36),rand(-8,22),rand(5,14)))
        p.z += 1.63*sin(p.x*.53+p.y)
        d = radial(.98+.52*sin(p.y*.29+i))
        side = Z.cross(d)
        tube([p-d*.32,p-d*.11,p+d*.17,p+d*.26],[.026,.084,.069,.035],feather,7)
        oval(p+d*.22+Z*.052,(.074,.074,.069),cream,6)
        tube([p+d*.26+Z*.044,p+d*.37+Z*.031],[.027,.005],gold,5)
        for sign in (-1,1):
            bank_angle = .32*sin(i*4)*sign
            sections = [(0,.09,.21,0),(.28,.14,.19,.106),(.46,.17,.12,.12),(.69,-.02,.075,.026),(.79,-.14,.012,-.04)]
            rows = []
            for span,lead,chord,h in sections:
                q = p+side*sign*span+d*lead+Z*(h+span*bank_angle+.36*sin(i*2.71+p.x)*span**1.6)
                rows.append([q,q-d*chord*.48+Z*.022,q-d*chord,q-d*chord*.48])
            loft(rows,lambda j,k: iron if j==3 else feather,True)
            tube([p-d*.14,p-d*.39+side*.076*sign],[.062,.033],cream,5)
    flock = flush('Coastal gulls')
    flock.driver_add('location',0).driver.expression = '0.094*(frame-1)'
    flock.driver_add('location',1).driver.expression = '0.146*(frame-1)'


def festival():
    group('06 • Offshore traffic')
    regatta()
    flight()
    for i,(x,y,z,r) in enumerate([(-178,326,31,7.3),(102,216,29,6.2),(261,492,111,7.1)]):
        p = V((x,y,z))*(1.21,1.38,1.12)[i]
        r *= (1.08,1.17,1.14)[i]
        color = ((.38,.21,.14),(.147,.246,.219),(.36,.259,.158))[i]
        canvas = [material('Faded sailcloth',tuple(c*f for c in color),.83,(1.6,.003),leaf=True)
                  for f in (.82,1,1.14)]
        rows = []
        stretch = (1.14,.86,1.24)[i]
        for s,h in [(.19,-1.49),(.32,-1.23),((.56,.75,.62)[i],-.78),(.9,-.39),(1,.04),
                    (.94,.46),(.77,.77),(.49,.96),(.12,1.07)]:
            rows.append([p+r*(radial(j*tau/96)*s*(1-(.009+.013*s)*cos(j*tau/6)+.008*(1-s)*sin(3*j+7*h+i))+Z*h*stretch+X*(.06+.05*i)*h*s) for j in range(96)])
        loft(rows,lambda j,k: trim if j==0 else canvas[0 if j==1 and (k//6+i)%5==0 else round(1+.69*sin(k//6*4.6+i)+.14*cos(j))],True,False)
        face(tuple(range(len(verts)-96,len(verts))),canvas[1])
        for j in range(0,96,6):
            tube([row[j]+radial(j*tau/96)*.026 for row in rows],.024,canvas[0],5,.06)
        q = p-Z*(r*1.49*stretch+2.33)
        box(q,(1.42,1.09,.14),trim)
        rim = [q+V((.71*cos(a),.55*sin(a),0))/max(abs(cos(a)),abs(sin(a)))
               for a in (k*tau/32 for k in range(33))]
        for b in rim[:-1]:
            rod(b,b+Z*1.04,.028,trim,5)
        for k in range(16):
            tube([b+Z*(.066*k)+(b-q)*.038*(-1)**(k+j) for j,b in enumerate(rim)],.034,wood,5)
        tube([b+Z*1.04 for b in rim],.057,trim)
        for j in range(8):
            joint = (rim[j*4]+Z*1.04).lerp(rows[0][j*12],.53)
            rod(rim[j*4]+Z*1.04,joint,.036,iron)
            for offset in (-3,3):
                rod(joint,rows[0][(j*12+offset)%96],.026,trim)
        burner = material('Propane flame',(1,.36,.069),glow=1)
        power = burner.node_tree.nodes['Principled BSDF'].inputs['Emission Strength']
        power.driver_add('default_value').driver.expression = f'32*max(0,sin(frame*.086+{i*2}))**8'
        lamp = bpy.data.lights.new('Burner bounce','POINT')
        lamp.color,lamp.shadow_soft_size = (1,.33,.074),.65
        lamp.driver_add('energy').driver.expression = f'68+560*max(0,sin(frame*.086+{i*2}))**8'
        place('Burner bounce',lamp,q+Z*3.04)
        tube([q+Z*1.78,q+Z*2.26,q+Z*2.94],[.095,.18,.021],burner,8)
        flush('Canvas aerostat %d'%i)


def cameras():
    group('07 • Cinema')
    def shot(name,pos,target,lens):
        data = bpy.data.cameras.new(name)
        data.lens,data.clip_end = lens,2000
        if name.startswith('Cam_'):
            # 65 mm negative, matching the existing horizontal fields of view.
            data.sensor_width = 52.63
            data.lens *= data.sensor_width/36
            data.dof.use_dof = True
            data.dof.focus_distance = (V(target)-V(pos)).length
            data.dof.aperture_fstop = 18 if name=='Cam_Ocean' else 13
            data.dof.aperture_blades = 9
        ob = place(name,data,pos)
        ob.rotation_euler = (V(target)-V(pos)).to_track_quat('-Z','Y').to_euler()
        return ob
    shot('Cam_Grand',(22,-89,24),(-1,0,7.55),28.4)
    shot('Cam_Ocean',(-3,-118,-13.05),(.5,0,6.35),35.8)
    shot('Cam_Back',(-3,114,5),(0,4,4.35),27.5)
    shot('Cam_Top',aerial_camera,(0,2.7,8),38.5)
    shot('Cam_East',(105,-24,11),(0,0,6),28)
    shot('Cam_West',(-105,-6,11),(0,0,6),25)
    hero = shot('Hero Flythrough',(0,-90,7),(0,0,6),32)
    for frame,label in [(1,'Ocean arrival'),(65,'Illuminated cedar threshold'),
                        (113,'Waterfall reveal'),(185,'Canopy ascent')]:
        scene.timeline_markers.new(label,frame=frame)
    # Frame the canopy and roof edges independently of their large combined boxes.
    bpy.context.view_layer.update()
    def corners(name):
        obj = bpy.data.objects[name]
        return [obj.matrix_world @ V(c) for c in obj.bound_box]
    crown = [point for ob in scene.objects
             if ob.name.startswith(('Sun leaves','Sunlit tips','Trailing oak')) and ob.location.z>8
             for point in corners(ob.name)]
    hall = bpy.data.objects['大雄宝殿 • gilded double eaves']
    roof = [hall.matrix_world @ V((-6+sign*x,-4.7+y,z))
            for sign in (-1,1) for x,y,z in ((2.88,0,7.74),(4.68,-2.46,6.72),(4.68,2.46,6.72))]
    hub = bpy.data.objects['Four linen sails'].location
    sweep = [hub+5.55*(X*cos(i*tau/32)+Z*sin(i*tau/32)) for i in range(32)]
    protected = [('oak crown',crown),('temple roof',roof),('windmill',corners('Flour mill')+sweep)]
    previous = None
    rear_subjects = [point for ob in scene.objects
                     if ob.name.startswith(('Free fall','Wind-sheared plunge spray','Northern lodge'))
                     for point in corners(ob.name)]
    # Carry forward motion across the cuts, with a softer approach to the door.
    beats = [
        (1,64,(-6,-118,-10.6),(5,-105,-12),(1,0,3.6),(0,0,4.9)),
        (65,112,(2.8,-21,3.21),(.04,-11.6,1.68),(0,-3,2.7),(0,-3.31,1.58)),
        (113,184,(35,94,9),(-30,106,16),(-2,9,4),(1,7,4.8)),
        (185,240,(-9,121,48),(0,23,121),(0,7,4),(0,1,8))]
    for first,last,start,end,look,finish in beats:
        for frame in range(first,last+1):
            t = (frame-first)/(last-first)
            t = .16*t+.84*t*t*(3-2*t)
            pos = V(start).lerp(V(end),t)
            if first==1:
                pos.x += 1.32*sin(pi*t)
            if first==65:
                pos.x += .76*sin(pi*t)
                hero.data.lens = 43-3*t*t
            if first==113:
                pos.y += 4*sin(pi*t)
                hero.data.lens = 26+1.4*sin(pi*t)
                pos.z += 2.1*sin(pi*t)
            if first==185:
                pos.z += 17*sin(pi*t)
                pos.x -= 13*sin(pi*t)
                hero.data.lens = 32+5*t*t*(3-2*t)-3*sin(pi*t)
            hero.location = pos
            view = (V(look).lerp(V(finish),t)-pos).to_track_quat('-Z','Y')
            if first!=65:
                # Fit the wide moves to the rotating sail envelope and highest sprays.
                right,up,forward = view @ X,view @ Y,view @ (-Z)
                aspect = scene.render.resolution_x/scene.render.resolution_y
                subjects = protected+[('falls',rear_subjects)] if first==113 else protected
                extent = max(max(abs(d.dot(right)),abs(d.dot(up))*aspect)/d.dot(forward)
                             for _,points in subjects for p in points for d in (p-pos,))
                hero.data.lens = min(32 if first==1 else hero.data.lens,.47*hero.data.sensor_width/extent)
            hero.data.keyframe_insert(data_path='lens',frame=frame)
            rot = view.to_euler()
            if previous is not None:
                rot.make_compatible(previous)
            previous = rot
            hero.rotation_euler = rot
            hero.keyframe_insert(data_path='location',frame=frame)
            hero.keyframe_insert(data_path='rotation_euler',frame=frame)
    scene.camera = hero
    # Check projected bounds on the actual interpolated camera, including both elevations.
    deps = bpy.context.evaluated_depsgraph_get()
    scene.frame_set(1)
    gate = corners('Sky-Gate')+corners('Sky-Gate crag')
    door_samples = [V((0,-3.55,1.43))]+[V((cos(a),-3.55,1.43+sin(a))) for a in (i*tau/8 for i in range(8))]
    doorway = [V((x,-3.55,z)) for x in (-1.6,1.6) for z in (.2,3)]
    fixed = [bpy.data.objects['Cam_'+label] for label in ('Grand','Ocean','Back','Top','East','West')]
    # Cache static bounding boxes. Confirm projected overlaps with a mesh ray
    # so gaps between individual leaves remain valid sightlines.
    scenery = []
    for ob in scene.objects:
        canopy = ob.name.startswith(('Sun leaves','Sunlit tips','Trailing oak')) and ob.location.z>8
        if canopy or ob.name.startswith(('Bough nest','Northern lodge','Flour mill','大雄宝殿 •','Twisted bole')):
            scenery.append((ob,corners(ob.name),ob.matrix_world.inverted(),canopy))
    warnings = {}
    def check(cam):
        projection = cam.calc_matrix_camera(deps,x=scene.render.resolution_x,y=scene.render.resolution_y) @ cam.matrix_world.inverted()
        def bounds(points):
            clip = [projection @ p.to_4d() for p in points]
            screen = [(p.x/p.w*.5+.5,p.y/p.w*.5+.5) for p in clip if p.w>0]
            return [(min(axis),max(axis)) for axis in zip(*screen)] or None
        def overlap(a,b):
            return a and b and all(max(x,u,0)<=min(y,v,1) for (x,y),(u,v) in zip(a,b))
        def flag(label):
            if cam==hero or scene.frame_current==1:
                raise ValueError(f'{label} in {cam.name} at {scene.frame_current}')
            warnings.setdefault((cam.name,label),set()).add(scene.frame_current)
        targets = []
        if cam in fixed:
            projected = [(ob,bounds(box),inv,inv @ cam.location,leaf)
                              for ob,box,inv,leaf in scenery]
            targets.append(('swing',bpy.data.objects['Rope swing'].matrix_world @ (-Z*4.25)))
            if scene.frame_current==1:
                for ob,box,_,leaf in scenery:
                    if not leaf and not ob.name.startswith('Twisted bole'):
                        center = sum(box,V((0,0,0)))/8
                        targets.extend((ob.name,center.lerp(point,.65)) for point in (box[0],box[6]))
                targets.append(('door',V((0,-3.55,1.43))))
                for label,points in [('gate',gate),('door',doorway),('oak',corners('Twisted bole and scaffold limbs'))]:
                    rect = bounds(points)
                    if not rect or not all(.015<=a and b<=.985 for a,b in rect):
                        print(f'Framing review {cam.name} {label}: {rect}')
        for label,target in targets:
            screen = bounds([target])
            for ob,rect,inv,eye,leaf in projected:
                if label==ob.name or not overlap(screen,rect):
                    continue
                ray = inv @ target-eye
                if ob.ray_cast(eye,ray.normalized(),distance=ray.length)[0]:
                    reason = 'canopy' if leaf else ob.name
                    warnings.setdefault((cam.name,f'{label} behind {reason}'),set()).add(scene.frame_current)
                    break
        margin = .025
        if (cam==hero and not 65<=scene.frame_current<=112) or (cam in fixed and scene.frame_current==1):
            for label,points in protected:
                rect = bounds(points)
                if not rect or not all(margin<=a and b<=1-margin for a,b in rect):
                    if cam==hero:
                        flag(label+' clipped')
                    else:
                        print(f'Framing review {cam.name} {label}: {rect}')
        focus = []
        if cam==hero and 65<=scene.frame_current<=112:
            focus = doorway
            for target in door_samples:
                ray = target-cam.location
                hit,_,_,_,blocker,_ = scene.ray_cast(deps,cam.location,ray.normalized(),distance=ray.length-.28)
                if hit:
                    flag(f'door behind {blocker.name}')
        elif cam.name=='Cam_Back' or (cam==hero and 113<=scene.frame_current<=184):
            focus = rear_subjects
        if focus and not all(margin<=a and b<=1-margin for a,b in bounds(focus)):
            raise ValueError(f'Subject clipped in {cam.name} at {scene.frame_current}: {bounds(focus)}')
    for frame in range(1,241):
        scene.frame_set(frame)
        for cam in fixed+[hero] if frame==1 else [hero]:
            check(cam)
    for (camera,label),frames in warnings.items():
        print(f'Projection review {camera} {label}: {len(frames)} frames, first {min(frames)}')
    scene.frame_set(1)


def build():
    configure()
    palette()
    islands(ocean())
    square()
    mill()
    village()
    great_oak()
    festival()
    cameras()


def validation_crop(label):
    # Native pixels, before denoising. The aerial crop straddles the SW water edge.
    render = scene.render
    x,y = {'Top':(360,0),'Back':(1368,0),'Ocean':(1365,243)}.get(label,(1440,468))
    render.use_border = render.use_crop_to_border = True
    render.border_min_x,render.border_max_x = x/render.resolution_x,(x+960)/render.resolution_x
    render.border_min_y,render.border_max_y = y/render.resolution_y,(y+720)/render.resolution_y
    scene.cycles.use_denoising = False
    stem = ROOT/'renders'/('validation_'+label.lower())
    if label=='Top':
        layer = bpy.context.view_layer
        layer.use_pass_transmission_direct = layer.use_pass_transmission_indirect = True
        layer.cycles.use_pass_volume_direct = layer.cycles.use_pass_volume_indirect = True
    render.filepath = str(stem)+'_raw.png'
    bpy.ops.render.render(write_still=True)
    if label=='Top':
        render.image_settings.file_format = 'OPEN_EXR_MULTILAYER'
        render.filepath = str(stem)+'_water.exr'
        bpy.data.images['Render Result'].save_render(render.filepath,scene=scene)
        sea = bpy.data.objects['Ripples • 1600 m']
        sea.is_shadow_catcher = layer.cycles.use_pass_shadow_catcher = True
        render.filepath = str(stem)+'_shadow.exr'
        bpy.ops.render.render(write_still=True)
        sea.is_shadow_catcher = layer.cycles.use_pass_shadow_catcher = False
        layer.use_pass_transmission_direct = layer.use_pass_transmission_indirect = False
        layer.cycles.use_pass_volume_direct = layer.cycles.use_pass_volume_indirect = False
        render.image_settings.file_format = 'PNG'
    render.use_border = render.use_crop_to_border = False
    scene.cycles.use_denoising = True


def previews():
    validate = '--validate' in sys.argv
    scene.cycles.samples = 256 if validate else 64
    scene.cycles.volume_bounces = 4 if validate else 2
    scene.render.resolution_x,scene.render.resolution_y = (3840,1632) if validate else (1280,544)
    hero = scene.camera
    scene.cycles.adaptive_threshold = .008 if validate else .026
    scene.render.use_persistent_data = True
    labels = ('Grand','Ocean','Back','Top')
    if validate:
        scene.cycles.use_adaptive_sampling = False
    prefix = 'validation_' if validate else 'preview_'
    for label in labels:
        scene.camera = bpy.data.objects['Cam_'+label]
        scene.render.filepath = str(ROOT/'renders'/(prefix+label.lower()+'.png'))
        bpy.ops.render.render(write_still=True)
        if validate:
            validation_crop(label)
    scene.camera = hero


if __name__ == '__main__':
    build()
    (ROOT/'renders').mkdir(exist_ok=True)
    scene.render.filepath = '//renders/hero_'
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'magical_treehouse_village.blend'))
    previews()
