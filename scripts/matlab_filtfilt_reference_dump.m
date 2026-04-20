function matlab_filtfilt_reference_dump(inputJsonPath, outputJsonPath)
inputData = jsondecode(fileread(inputJsonPath));

dt = inputData.dt;
filtfs = inputData.frequencies;
trace = double(inputData.trace(:)');
Rp = .01;
Rs = 3;
nyq = (1000 / dt) / 2;

payload = struct();
payload.dt = dt;
payload.trace_length = numel(trace);
payload.results = cell(1, numel(filtfs));
working = trace;

for iFreq = 1:numel(filtfs)
    frequency = filtfs(iFreq);
    Wp = [(frequency - 3) / nyq, (frequency + 3) / nyq];
    Ws = [(frequency - .5) / nyq, (frequency + .5) / nyq];
    [n, Wn] = buttord(Wp, Ws, Rp, Rs);
    if n > 2
        n = 2;
    end
    [b, a] = butter(n, Wn, 'stop');
    working = filtfilt(double(b), double(a), working);

    result = struct();
    result.frequency = frequency;
    result.order = n;
    result.wn = Wn;
    result.b = b;
    result.a = a;
    result.filtered = working;
    payload.results{iFreq} = result;
end

payload.final_filtered = working;

jsonText = jsonencode(payload);
fid = fopen(outputJsonPath, 'w');
fprintf(fid, '%s', jsonText);
fclose(fid);
end
