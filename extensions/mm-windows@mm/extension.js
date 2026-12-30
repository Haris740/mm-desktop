/* MM Window Effects. Cinnamon already animates a new or closing window with one
 * call to actor.ease(); we swap in our own start and end points for that call.
 * GPL-2.0-or-later. The hooking method follows klangman's ShouldAnimateManager. */
const Main = imports.ui.main;
const Meta = imports.gi.Meta;
const Clutter = imports.gi.Clutter;
const Settings = imports.ui.settings;

const UUID = 'mm-windows@mm';
const options = { openEffect: 'pop', closeEffect: 'shrink', duration: 220 };
let settings = null, previous = null, hook = null, active = false;

// how a window looks before it appears, or after it has gone
const LOOKS = {
    pop:    { opacity: 0, scale_x: 0.72, scale_y: 0.72 },
    shrink: { opacity: 0, scale_x: 0.55, scale_y: 0.55 },
    slide:  { opacity: 0, translation_y: 90 },
    drop:   { opacity: 0, translation_y: -110 },
    unfold: { opacity: 0, scale_y: 0.04 },
    fade:   { opacity: 0 },
};

function swapEase(actor, opening, name) {
    const original = actor.ease;
    const x = actor.x, y = actor.y;
    actor.ease = function (params) {
        actor.ease = original;
        const look = LOOKS[name];
        const next = {
            duration: options.duration,
            mode: !opening ? Clutter.AnimationMode.EASE_IN_QUAD
                : name === 'pop' || name === 'drop' ? Clutter.AnimationMode.EASE_OUT_BACK
                : Clutter.AnimationMode.EASE_OUT_CUBIC,
            onStopped: params.onStopped,        // Cinnamon's own tidy-up must still run
        };
        if (opening) {
            actor.set_position(x, y);
            for (const key in look) actor[key] = look[key];
            next.opacity = params.opacity;
            next.scale_x = 1;
            next.scale_y = 1;
            next.translation_y = 0;
        } else {
            Object.assign(next, look);
        }
        original.call(actor, next);
    };
}

function init(metadata) {}

function enable() {
    settings = new Settings.ExtensionSettings(options, UUID);
    settings.bind('open-effect', 'openEffect');
    settings.bind('close-effect', 'closeEffect');
    settings.bind('duration', 'duration');
    active = true;
    previous = Main.wm._shouldAnimate;
    const before = previous;
    hook = function (actor, types) {
        const normal = before.apply(this, [actor, types]);
        if (!active || !actor || !actor.meta_window || Main.modalCount || !Main.animations_enabled)
            return normal;
        const type = actor.meta_window.window_type;
        if (![Meta.WindowType.NORMAL, Meta.WindowType.DIALOG, Meta.WindowType.MODAL_DIALOG].includes(type))
            return normal;
        const stack = new Error().stack;
        const opening = stack.includes('_mapWindow@');
        if (!opening && !stack.includes('_destroyWindow@'))
            return normal;                      // minimize and the rest stay as they are
        const name = opening ? options.openEffect : options.closeEffect;
        if (!LOOKS[name])
            return normal;
        const kind = opening ? 'desktop_effects_map_type' : 'desktop_effects_close_type';
        const chosen = this[kind];
        this[kind] = 'traditional';             // the path that makes a single ease() call
        swapEase(actor, opening, name);
        imports.mainloop.idle_add(() => { this[kind] = chosen; return false; });
        return true;
    };
    Main.wm._shouldAnimate = hook;
}

function disable() {
    active = false;
    if (Main.wm._shouldAnimate === hook)        // else another effect sits on top of us
        Main.wm._shouldAnimate = previous;
    if (settings) settings.finalize();
    settings = null;
}
