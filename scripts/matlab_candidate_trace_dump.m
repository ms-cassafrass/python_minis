function matlab_candidate_trace_dump(abfPath, minisRepoPath, outputJsonPath, candidateLimit)
if nargin < 4
    candidateLimit = 50;
end

addpath(fullfile(minisRepoPath, 'source_code'));

dataProperties = loadABF(abfPath);
dt = dataProperties.dt;
numSweeps = dataProperties.hd.lActualEpisodes;

detectionParameters.sampleInterval = dt;
detectionParameters.SWstart = 10;
detectionParameters.BLduration = 2;
detectionParameters.refractoryPeriod = 2.5;
detectionParameters.Amplobound = 0.02;
detectionParameters.Ampupbound = 10;
detectionParameters.smoothWindow = round(1.5/dt);
detectionParameters.RTinterval = '10-90%';

filtering.state = 'on';
filtering.nSweeps = numSweeps;
filtering.excludedTimes.startPulse = [];
filtering.excludedTimes.endPulse = [];
filtering.filtfs = {'50, 150'};

V = dataProperties.sweep;
[filterV, ~] = filterMinis(V, dt, filtering, false);
vsmooth = gsmooth(filterV, detectionParameters.smoothWindow, 3);
[~, originalPeakInd] = findpeaks(double(vsmooth));

initt = dt * (0:length(V) - 1);
excludedT = [];
excludedIndices = round(excludedT/dt) + 1;
exclIndLogical = zeros(1, length(initt));
if ~isempty(excludedIndices)
    exclIndLogical(excludedIndices) = 1;
end
nBLduration = round(detectionParameters.BLduration/dt);
nSWupbound = floor(detectionParameters.SWstart/dt);
nRefractory = ceil(detectionParameters.refractoryPeriod/dt);
circ = detectionParameters.SWstart + nBLduration;
response = ones(1, 1 + 2*circ);
excludedIndices = logical(conv(exclIndLogical, response, 'same'));
startupExclusionEnd = round((detectionParameters.SWstart + detectionParameters.refractoryPeriod)/dt - 1);
if startupExclusionEnd > 0
    excludedIndices(1:startupExclusionEnd) = true;
end
peaksToKeep = zeros(1, length(initt));
peaksToKeep(originalPeakInd) = 1;
peaksToKeep(logical(peaksToKeep) & excludedIndices) = 0;
peakIndices = find(logical(peaksToKeep));

finalisedPeakIndices = [];
peakTimes = [];
finalisedPeaks = [];
trace = cell(1, candidateLimit);
traceCounter = 0;

for iPeak = 1:length(peakIndices)
    if traceCounter >= candidateLimit
        break
    end

    peakIndex = peakIndices(iPeak);
    peakTime = initt(peakIndex);
    entry = struct();
    entry.candidate_peak_index = peakIndex - 1;
    entry.candidate_peak_time_ms = peakTime;
    entry.candidate_peak_value = vsmooth(peakIndex);
    entry.accepted_peaks_before = finalisedPeakIndices - 1;

    refractoryPeakIndices = peakIndices(peakIndices > peakIndex & peakIndices <= peakIndex + nRefractory);
    refractoryPeaks = vsmooth(refractoryPeakIndices);
    if isempty(refractoryPeaks)
        maxRefractoryPeak = [];
        entry.max_refractory_peak = [];
    else
        maxRefractoryPeak = max(refractoryPeaks);
        entry.max_refractory_peak = maxRefractoryPeak;
    end
    if ~isempty(maxRefractoryPeak) && vsmooth(peakIndex) <= maxRefractoryPeak
        entry.decision = 'reject';
        entry.reason = 'refractory_future_higher_or_equal';
        traceCounter = traceCounter + 1;
        trace{traceCounter} = entry;
        continue
    end

    if ~isempty(peakTimes) && peakTime - peakTimes(end) <= detectionParameters.refractoryPeriod
        entry.decision = 'reject';
        entry.reason = 'refractory_behind_finalised_peak';
        traceCounter = traceCounter + 1;
        trace{traceCounter} = entry;
        continue
    end

    if ~isempty(finalisedPeakIndices)
        iSWstart = max([peakIndex - nSWupbound + 1, finalisedPeakIndices(end)]);
    else
        iSWstart = max([peakIndex - nSWupbound + 1, round(.5*nSWupbound)]);
    end
    entry.i_sw_start = iSWstart - 1;

    [trough, iTrough] = min(vsmooth(iSWstart:peakIndex));
    iTrialBLend = min([iSWstart - 1 + iTrough + round(.2*nBLduration), peakIndex - 4]);
    if ~isempty(finalisedPeakIndices)
        iTrialBLstart = max([iTrialBLend - nBLduration + 1, finalisedPeakIndices(end)]);
    else
        iTrialBLstart = iTrialBLend - nBLduration + 1;
    end
    entry.i_trough = iSWstart - 1 + iTrough - 1;
    entry.trough_value = trough;
    entry.trial_bl_start = iTrialBLstart - 1;
    entry.trial_bl_end = iTrialBLend - 1;
    if iTrialBLstart < 1 || iTrialBLend <= iTrialBLstart
        entry.decision = 'reject';
        entry.reason = 'invalid_trial_baseline';
        traceCounter = traceCounter + 1;
        trace{traceCounter} = entry;
        continue
    end

    trialBL = mean(vsmooth(iTrialBLstart:iTrialBLend));
    entry.trial_bl = trialBL;
    betweenPeaks = originalPeakInd(originalPeakInd >= iSWstart - 1 + iTrough & originalPeakInd < peakIndex - 1);
    entry.intervening_peak_indices = betweenPeaks - 1;
    higherIntervening = ~isempty(betweenPeaks) && max(vsmooth(betweenPeaks)) >= vsmooth(peakIndex);
    entry.higher_intervening = higherIntervening;
    if higherIntervening
        entry.decision = 'reject';
        entry.reason = 'higher_intervening_peak';
        traceCounter = traceCounter + 1;
        trace{traceCounter} = entry;
        continue
    end

    amp = vsmooth(peakIndex) - trialBL;
    entry.amp = amp;
    if amp > detectionParameters.Amplobound && amp < detectionParameters.Ampupbound
        [~, ~, i10, ~, i50, ~, i90] = calcRT(detectionParameters.RTinterval, initt(iTrialBLend:peakIndex), vsmooth(iTrialBLend:peakIndex), trialBL);
        part1RT = i50 - i10;
        part2RT = i90 - i50;
        if part2RT <= 0
            ratio = Inf;
        else
            ratio = part1RT / part2RT;
        end
        entry.calc_rt_indices = struct('i10', iTrialBLend + i10 - 2, 'i50', iTrialBLend + i50 - 2, 'i90', iTrialBLend + i90 - 2);
        entry.part1_rt = part1RT;
        entry.part2_rt = part2RT;
        entry.rise_ratio = ratio;

        if ratio >= 5
            newSWstart = peakIndices(find(peakIndices >= iTrialBLend, 1));
            entry.correct_bl_first_candidate = newSWstart - 1;
            if newSWstart < peakIndex
                [pass, amp, trialBL, iTrialBLstart, iTrialBLend, ~, ~, i10, ~, i50, ~, i90] = correctBL(vsmooth, initt, detectionParameters.RTinterval, ...
                    newSWstart, peakIndex, nBLduration, detectionParameters.Amplobound, detectionParameters.Ampupbound, numel(finalisedPeakIndices), ...
                    finalisedPeakIndices, false);
                entry.correct_bl_first_pass = pass;
                entry.correct_bl_first_amp = amp;
                entry.correct_bl_first_trial_bl = trialBL;
                entry.correct_bl_first_trial_bl_start = iTrialBLstart - 1;
                entry.correct_bl_first_trial_bl_end = iTrialBLend - 1;
                entry.correct_bl_first_indices = struct('i10', iTrialBLend + i10 - 2, 'i50', iTrialBLend + i50 - 2, 'i90', iTrialBLend + i90 - 2);
                if ~pass
                    entry.decision = 'reject';
                    entry.reason = 'correct_bl_first_failed';
                    traceCounter = traceCounter + 1;
                    trace{traceCounter} = entry;
                    continue
                end
                part1RT = i50 - i10;
                part2RT = i90 - i50;
                if part2RT <= 0
                    ratio = Inf;
                else
                    ratio = part1RT / part2RT;
                end
                entry.rise_ratio_after_first_correct_bl = ratio;
                if ratio >= 5
                    newSWstart = peakIndices(find(peakIndices >= iTrialBLend, 1));
                    entry.correct_bl_second_candidate = newSWstart - 1;
                    if newSWstart ~= peakIndex
                        [pass, amp, trialBL, iTrialBLstart, iTrialBLend, ~, ~, i10, ~, i50, ~, i90] = correctBL(vsmooth, initt, detectionParameters.RTinterval, ...
                            newSWstart, peakIndex, nBLduration, detectionParameters.Amplobound, detectionParameters.Ampupbound, numel(finalisedPeakIndices), ...
                            finalisedPeakIndices, false);
                        entry.correct_bl_second_pass = pass;
                        entry.correct_bl_second_amp = amp;
                        entry.correct_bl_second_trial_bl = trialBL;
                        entry.correct_bl_second_trial_bl_start = iTrialBLstart - 1;
                        entry.correct_bl_second_trial_bl_end = iTrialBLend - 1;
                        entry.correct_bl_second_indices = struct('i10', iTrialBLend + i10 - 2, 'i50', iTrialBLend + i50 - 2, 'i90', iTrialBLend + i90 - 2);
                    end
                    if ~pass
                        entry.decision = 'reject';
                        entry.reason = 'correct_bl_second_failed';
                        traceCounter = traceCounter + 1;
                        trace{traceCounter} = entry;
                        continue
                    end
                end
            end
        elseif ratio <= .2
            newPeakIndex = peakIndices(find(peakIndices < peakIndex, 1, 'last'));
            if ~isempty(newPeakIndex)
                entry.shifted_peak_candidate = newPeakIndex - 1;
            end
            if ~isempty(newPeakIndex) && newPeakIndex > iTrialBLend
                newAmp = vsmooth(newPeakIndex) - trialBL;
                entry.shifted_peak_amp = newAmp;
                if newAmp > detectionParameters.Amplobound && newAmp < detectionParameters.Ampupbound
                    peakIndex = newPeakIndex;
                    peakTime = initt(newPeakIndex);
                    amp = newAmp;
                    entry.shifted_peak_accepted = true;
                    entry.candidate_peak_index_after_shift = peakIndex - 1;
                    entry.candidate_peak_time_ms_after_shift = peakTime;
                end
            end
        end

        baselineOffset = iTrialBLstart - 1 + i10 - iTrialBLend;
        baselineTooFar = (strcmpi(detectionParameters.RTinterval, '10-90%') && baselineOffset > ceil(.5*nBLduration)) || ...
            (strcmpi(detectionParameters.RTinterval, '20-80%') && baselineOffset > nBLduration);
        entry.baseline_offset = baselineOffset;
        entry.baseline_too_far = baselineTooFar;
        if baselineTooFar
            iSWstart = iTrialBLstart - 1 + i10 - ceil(.5*nBLduration);
            [~, iTrough] = min(vsmooth(iSWstart:peakIndex));
            iTrialBLend = min([iSWstart - 1 + iTrough + round(.2*nBLduration), peakIndex - 4]);
            iTrialBLstart = iTrialBLend - nBLduration + 1;
            trialBL = mean(vsmooth(iTrialBLstart:iTrialBLend));
            amp = vsmooth(peakIndex) - trialBL;
            entry.baseline_correction_i_sw_start = iSWstart - 1;
            entry.baseline_correction_i_trough = iSWstart - 1 + iTrough - 1;
            entry.baseline_correction_trial_bl_start = iTrialBLstart - 1;
            entry.baseline_correction_trial_bl_end = iTrialBLend - 1;
            entry.baseline_correction_trial_bl = trialBL;
            entry.baseline_correction_amp = amp;
            if amp > detectionParameters.Amplobound && amp < detectionParameters.Ampupbound
                finalisedPeakIndices(end + 1) = peakIndex;
                peakTimes(end + 1) = peakTime;
                finalisedPeaks(end + 1) = vsmooth(peakIndex);
                entry.decision = 'accept';
                entry.reason = 'accept_after_baseline_correction';
                entry.accepted_peak_index = peakIndex - 1;
                entry.accepted_amplitude = amp;
            else
                entry.decision = 'reject';
                entry.reason = 'baseline_correction_amplitude_out_of_bounds';
            end
            traceCounter = traceCounter + 1;
            trace{traceCounter} = entry;
            continue
        end

        finalisedPeakIndices(end + 1) = peakIndex;
        peakTimes(end + 1) = peakTime;
        finalisedPeaks(end + 1) = vsmooth(peakIndex);
        entry.decision = 'accept';
        entry.reason = 'primary_accept';
        entry.accepted_peak_index = peakIndex - 1;
        entry.accepted_amplitude = amp;
        traceCounter = traceCounter + 1;
        trace{traceCounter} = entry;
    else
        ampFull = vsmooth(peakIndex) - trough;
        entry.amp_full = ampFull;
        if ~isempty(finalisedPeakIndices) && ampFull > detectionParameters.Amplobound && ampFull < detectionParameters.Ampupbound && ...
                finalisedPeaks(end) > vsmooth(peakIndex) && peakIndex - finalisedPeakIndices(end) <= 3 * nSWupbound
            [~, ~, i10, ~, i50, ~, i90] = calcRT(detectionParameters.RTinterval, initt(iSWstart - 1 + iTrough:peakIndex), ...
                vsmooth(iSWstart - 1 + iTrough:peakIndex), trough);
            part1RT = i50 - i10;
            part2RT = i90 - i50;
            if part2RT <= 0
                ratio = Inf;
            else
                ratio = part1RT / part2RT;
            end
            entry.secondary_rise_ratio = ratio;
            entry.secondary_i10 = iSWstart + iTrough + i10 - 4;
            if ratio < 2.5 && ratio > .3 && i10 < nBLduration
                finalisedPeakIndices(end + 1) = peakIndex;
                peakTimes(end + 1) = peakTime;
                finalisedPeaks(end + 1) = vsmooth(peakIndex);
                entry.decision = 'accept';
                entry.reason = 'secondary_accept';
                entry.accepted_peak_index = peakIndex - 1;
                entry.accepted_amplitude = ampFull;
            else
                entry.decision = 'reject';
                entry.reason = 'secondary_rise_shape_failed';
            end
        else
            entry.decision = 'reject';
            entry.reason = 'amplitude_out_of_bounds';
        end
        traceCounter = traceCounter + 1;
        trace{traceCounter} = entry;
    end
end

payload.candidates = trace(1:traceCounter);
jsonText = jsonencode(payload);
fid = fopen(outputJsonPath, 'w');
fprintf(fid, '%s', jsonText);
fclose(fid);
end
