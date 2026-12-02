"""Chart-only hand demand in two equipment scenarios, from the frozen v53 export.

Channels are action measurements. Their units need empirical calibration before
comparing different actions; none of these constants defines a human speed limit.
"""
import numpy as np

GROUPS = ("hand", "NOTES", "JACK", "CHORD", "DELAY", "SCRATCH", "TECH", "STAMINA", "SOF-LAN")


def actions(m):
    """Return named features and two nonnegative matrices in the same physical units."""
    motion = m[:,21:93].reshape(-1,12,6)
    mini = m[:,106:116]
    # Export order for the last 248 logged values is v52::physicalInputs.
    # Its last 8 x 10 are keyboard-only v47 humanMechanics in detailOrder.
    human = np.expm1(m[:,285:].reshape(-1,8,10))
    labels, groups, keys, deck = [], [], [], []

    def add(group, label, keyboard, controller=None):
        groups.append(group)
        labels.append(label)
        keys.append(keyboard)
        deck.append(keyboard if controller is None else controller)

    def window(group, channel, physical, controller=None):
        for i,period in ((0,"1s"), (1,"4s"), (2,"12s"), (4,"rms")):
            add(group, channel+"_"+period, motion[:,physical,i],
                None if controller is None else motion[:,controller,i])

    # Both hands are measured; total activity and the busier hand constrain every pattern.
    window("hand","busier_hand",1)
    window("hand","occupied_fingers",5)
    window("NOTES","fresh_keys",4)
    add("NOTES","distributed_keys",np.power(m[:,16]/12.5,1./1.27))
    window("JACK","same_finger_reuse",2)
    add("JACK","restrike_chains",15.*np.sinh(m[:,17]/720.))
    add("JACK","short_repeats_3s",mini[:,1])
    add("JACK","short_repeats_top_tenth",mini[:,4])
    window("CHORD","grip_changes",3)
    add("CHORD","confirmed_grip_and_return",m[:,116])
    # Invert v50's display mapping to retain the rate of separately timed strokes.
    add("DELAY","separated_onsets",13.5*np.sinh(m[:,10]/720.))
    window("SCRATCH","scratch_heads",6)
    window("SCRATCH","scratch_restrikes",7)
    window("SCRATCH","keys_during_scratch_hold",11)
    window("SCRATCH","scratch_and_keys",8,9)
    # residualTechnical discounts explained work at each onset, including learned motifs.
    add("TECH","unexplained_coordination",np.power(m[:,9]/68.,1./1.31)*m[:,105])
    add("STAMINA","work_after_recovery",m[:,13]/400.)
    add("STAMINA","sustained_key_work",motion[:,0,4])
    add("SOF-LAN","reading_peak",human[:,7,1])
    add("SOF-LAN","reading_recovery",human[:,7,6])
    arrays=[np.maximum(0.,np.column_stack(cols)) for cols in (keys,deck)]
    assert all(np.isfinite(a).all() for a in arrays)
    return labels,np.array(groups),*arrays
