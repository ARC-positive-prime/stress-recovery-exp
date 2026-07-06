function frontal_alpha_from_user_ica()
% Frontal alpha power + F3/F4 asymmetry, re-run on the user's manually
% ICA-cleaned dataset (eye components removed by hand), instead of the
% automated Makoto/ICLabel pipeline's eeg_cleaned.set.
%
% This dataset was built from the same original continuous 1,196,308-sample
% recording (confirmed via EEG.etc.clean_sample_mask length) but cleaned
% with clean_rawdata's BurstRejection='on', which deletes whole "dirty"
% time chunks rather than ASR-correcting them in place. The result is
% fragmented into ~1165 contiguous "clean" runs separated by boundary
% events. clean_sample_mask (true = retained) gives the exact mapping from
% original-recording sample index to this final dataset's sample index, so
% phase windows are computed in original-recording time and then split into
% whatever contiguous retained runs fall inside them; PSD is computed
% per-run and averaged (duration-weighted) rather than run naively across
% boundaries.

t0 = tic;
root = 'C:\Users\ARCLP\Documents\Code\MIST-stress';
eeglab_root = 'C:\Users\ARCLP\Documents\MATLAB\eeglab2025.1.0';
addpath(genpath(fullfile(eeglab_root, 'functions')));
addpath(eeglab_root);

user_set_dir = 'C:\Users\ARCLP\OneDrive - UTS\ARCLP\ImageExperiment\stress recovery trial';
EEG = pop_loadset('filename', 'ICA-removed-eye-artifact.set', 'filepath', user_set_dir);
fprintf('[%.1fs] Loaded: %d chans, %d pnts, srate=%g\n', toc(t0), EEG.nbchan, EEG.pnts, EEG.srate);

mask = logical(EEG.etc.clean_sample_mask(:)); % true = retained, length = original recording
orig_n = numel(mask);
final_idx_of_orig = cumsum(mask); % where mask(i) true, this is the 1-based index into EEG.data
final_idx_of_orig(~mask) = NaN;
% clean_sample_mask has one more true than EEG.pnts (trailing boundary-marker
% quirk); clip so the last "true" sample maps to the last real column.
final_idx_of_orig = min(final_idx_of_orig, EEG.pnts);

% ---- same wall<->LSL anchor as before, but with THIS pipeline's actual
% effective sample rate (250.011 Hz) applied to the ORIGINAL recording ----
ANCHOR_WALL = datetime(2026,7,1,12,35,2);
ANCHOR_LSL  = 6948.164418754526;
EEG_LAST_LSL = 11733.176275069447;
ORIG_SRATE = EEG.srate; % 250.011, matches real effective rate of the original 1,196,308-sample stream

wall2lsl = @(dt) ANCHOR_LSL + seconds(dt - ANCHOR_WALL);
lsl2origidx = @(lsl_t) round((lsl_t - ANCHOR_LSL) * ORIG_SRATE) + 1;

sessions = struct();
sessions(1).session = 2; sessions(1).condition = 'neutral';
sessions(1).bounds = [ ...
    datetime(2026,7,1,12,43,17.421), datetime(2026,7,1,12,45,17.423), ...
    datetime(2026,7,1,12,50,49.728), datetime(2026,7,1,12,54,12.574), ...
    datetime(2026,7,1,12,59,24.681), datetime(2026,7,1,13, 4,24.682), ...
    datetime(2026,7,1,13, 7,34.000)];
sessions(2).session = 3; sessions(2).condition = 'positive';
sessions(2).bounds = [ ...
    datetime(2026,7,1,13, 8,23.108), datetime(2026,7,1,13,10,23.112), ...
    datetime(2026,7,1,13,16,20.859), datetime(2026,7,1,13,19,27.928), ...
    datetime(2026,7,1,13,24,36.349), datetime(2026,7,1,13,29,36.354), ...
    datetime(2026,7,1,13,32,27.000)];
sessions(3).session = 4; sessions(3).condition = 'negative';
sessions(3).bounds = [ ...
    datetime(2026,7,1,13,33,14.361), datetime(2026,7,1,13,35,14.367), ...
    datetime(2026,7,1,13,40, 7.889), datetime(2026,7,1,13,43, 1.518), ...
    datetime(2026,7,1,13,48, 7.593), datetime(2026,7,1,13,53, 7.602), ...
    datetime(2026,7,1,13,55,58.000)];

phase_names = {'blank_baseline','mist_stress','taskswitch_poststress', ...
               'image_viewing','blank_recovery','taskswitch_recovery'};

frontal_labels = {'Fp1','Fp2','F3','F4','Fz'};
frontal_idx = find(ismember({EEG.chanlocs.labels}, frontal_labels));
f3_idx = find(strcmp({EEG.chanlocs.labels}, 'F3'));
f4_idx = find(strcmp({EEG.chanlocs.labels}, 'F4'));

min_run_s = 1.0; % skip retained runs shorter than this (too short for a meaningful spectral estimate)

function [band_power, cov_frac, used_s] = welch_band_power(chan_idx, orig_start, orig_end)
    % Find contiguous retained runs within [orig_start, orig_end], run pwelch
    % per run, duration-weight-average the alpha band power across runs and
    % across the requested channels.
    nominal_s = (orig_end - orig_start + 1) / ORIG_SRATE;
    sub_mask = mask(orig_start:orig_end);
    d = diff([0; sub_mask(:); 0]);
    run_starts = find(d == 1);
    run_ends   = find(d == -1) - 1;

    tot_pow = zeros(1, numel(chan_idx));
    tot_w = 0;
    used_samples = 0;
    for r = 1:numel(run_starts)
        run_len = run_ends(r) - run_starts(r) + 1;
        if run_len < min_run_s * ORIG_SRATE
            continue
        end
        orig_r_start = orig_start + run_starts(r) - 1;
        orig_r_end   = orig_start + run_ends(r) - 1;
        f_start = final_idx_of_orig(orig_r_start);
        f_end   = final_idx_of_orig(orig_r_end);
        win = min(round(2*ORIG_SRATE), run_len);
        nov = round(win/2);
        for ci = 1:numel(chan_idx)
            [pxx, f] = pwelch(double(EEG.data(chan_idx(ci), f_start:f_end)), hamming(win), nov, win, ORIG_SRATE);
            band = f >= 8 & f <= 13;
            p = trapz(f(band), pxx(band));
            tot_pow(ci) = tot_pow(ci) + p * run_len;
        end
        tot_w = tot_w + run_len;
        used_samples = used_samples + run_len;
    end
    if tot_w == 0
        band_power = nan(1, numel(chan_idx));
    else
        band_power = tot_pow / tot_w;
    end
    used_s = used_samples / ORIG_SRATE;
    cov_frac = used_s / nominal_s;
end

pooled_results = {};
asym_results = {};
prow = 0; arow = 0;

for si = 1:numel(sessions)
    s = sessions(si);
    for pi = 1:numel(phase_names)
        t_start = s.bounds(pi);
        t_end   = s.bounds(pi+1);
        lsl_start = wall2lsl(t_start);
        lsl_end   = wall2lsl(t_end);
        truncated = false;
        if lsl_end > EEG_LAST_LSL
            lsl_end = EEG_LAST_LSL;
            truncated = true;
        end
        orig_start = max(1, lsl2origidx(lsl_start));
        orig_end   = min(orig_n, lsl2origidx(lsl_end));

        prow = prow + 1; arow = arow + 1;
        if orig_end - orig_start < 10 * ORIG_SRATE
            pooled_results(prow,:) = {s.session, s.condition, phase_names{pi}, NaN, NaN, true}; %#ok<AGROW>
            asym_results(arow,:) = {s.session, s.condition, phase_names{pi}, NaN, NaN, NaN, true}; %#ok<AGROW>
            continue
        end

        [pow_frontal, cov1, ~] = welch_band_power(frontal_idx, orig_start, orig_end);
        pooled_power = mean(pow_frontal);
        pooled_results(prow,:) = {s.session, s.condition, phase_names{pi}, pooled_power, cov1, truncated}; %#ok<AGROW>

        [pow_f3f4, cov2, ~] = welch_band_power([f3_idx f4_idx], orig_start, orig_end);
        p3 = pow_f3f4(1); p4 = pow_f3f4(2);
        asym = log(p4) - log(p3);
        asym_results(arow,:) = {s.session, s.condition, phase_names{pi}, p3, p4, asym, truncated}; %#ok<AGROW>

        fprintf('[%.1fs] %s / %-22s coverage=%.0f%%  pooled=%.3f  F3=%.3f F4=%.3f asym=%.3f\n', ...
            toc(t0), s.condition, phase_names{pi}, cov1*100, pooled_power, p3, p4, asym);
    end
end

out_dir = fullfile(root, 'analysis', 'output');
T1 = cell2table(pooled_results, 'VariableNames', ...
    {'session','condition','phase','frontal_alpha_power_uv2','coverage_fraction','truncated'});
writetable(T1, fullfile(out_dir, 'frontal_alpha_power_userICA.csv'));

T2 = cell2table(asym_results, 'VariableNames', ...
    {'session','condition','phase','f3_alpha_power_uv2','f4_alpha_power_uv2','asymmetry_ln_f4_minus_ln_f3','truncated'});
writetable(T2, fullfile(out_dir, 'frontal_alpha_asymmetry_userICA.csv'));

fprintf('[%.1fs] Wrote frontal_alpha_power_userICA.csv and frontal_alpha_asymmetry_userICA.csv\n', toc(t0));
disp(T1);
disp(T2);
end
